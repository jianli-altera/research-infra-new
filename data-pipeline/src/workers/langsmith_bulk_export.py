#!/usr/bin/env python3
"""
LangSmith Bulk Export - Modal cron jobs for automatic trace export.

This module provides scheduled jobs that:
1. Export production traces from LangSmith to GCS (Parquet format)
2. Extract conversations from the exported traces

Schedule: Every 6 hours, processing the last 24 hours of data.
Idempotency: Both stages skip already-processed hours automatically.

Projects:
- longcut-web: Production web app traces
- longcut: Production extension traces

Usage:
    # Deploy to Modal (from data-pipeline/ directory)
    cd data-pipeline && modal deploy -m workers.modal.langsmith_bulk_export --env longdev

    # Run manually for testing (from data-pipeline/ directory)
    cd data-pipeline && modal run -m workers.modal.langsmith_bulk_export::export_traces_cron
    cd data-pipeline && modal run -m workers.modal.langsmith_bulk_export::extract_conversations_cron
    cd data-pipeline && modal run -m workers.modal.langsmith_bulk_export::run_full_pipeline
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import modal

from src.workers.config import (
    GCS_SECRET,
    INPUT_BUCKET,
    LANGSMITH_SECRET,
    app,
    trace_image,
)

# =============================================================================
# Project Configuration
# =============================================================================

# LangSmith project configurations
# Format: {"name": project_name, "id": project_id}
# Project IDs can be found in LangSmith dashboard under Project Settings
#
# To add a new project or update an ID:
# 1. Find the project ID in LangSmith dashboard (Project Settings > General)
# 2. Add/update the entry below
PROJECTS = [
    {
        "name": "longcut-web",
        # Default project ID for longcut-web
        "id": "e81c848e-2779-4f9d-8235-d554abc1ee57",
    },
    {
        "name": "longcut",
        # Project ID for longcut extension - update this with actual ID
        # Leave empty to skip this project until configured
        "id": "7c512d2b-9ffe-408e-873d-efbd560bac92",
    },
]

# How many hours to look back each run
LOOKBACK_HOURS = 24

# GCS bucket for trace exports
TRACE_BUCKET = INPUT_BUCKET

# Concurrency for parallel exports
MAX_CONCURRENT_EXPORTS = 5

# Image with all dependencies for export (includes boto3 for GCS client)
export_image = trace_image.pip_install("requests", "pytz", "boto3", "botocore")


# =============================================================================
# Helper Functions
# =============================================================================


def get_langsmith_headers(api_key: str) -> Dict[str, str]:
    """Get headers for LangSmith API requests, including workspace ID."""
    workspace_id = os.environ.get("PROD_WORKSPACE_ID")
    headers = {
        "X-API-Key": api_key,
        "Content-Type": "application/json",
    }
    if workspace_id:
        headers["X-Tenant-Id"] = workspace_id
    return headers


def generate_hourly_ranges(
    start_date: datetime,
    end_date: datetime,
) -> List[Tuple[datetime, datetime]]:
    """
    Generate hourly time ranges between start and end dates.

    Args:
        start_date: Start date (timezone-aware)
        end_date: End date (timezone-aware)

    Returns:
        List of (start_time, end_time) tuples
    """
    ranges = []
    current = start_date

    while current < end_date:
        hour_start = current
        hour_end = current + timedelta(hours=1)
        ranges.append((hour_start, hour_end))
        current = hour_end

    return ranges


def format_time_range(start_time: datetime) -> str:
    """Format a start time into time range string for directory naming."""
    import pytz

    pst = pytz.timezone("America/Los_Angeles")
    if start_time.tzinfo is None:
        start_pst = pst.localize(start_time)
    else:
        start_pst = start_time.astimezone(pst)

    end_pst = start_pst + timedelta(hours=1)
    return f"{start_pst.strftime('%Y-%m-%d_%H')}-{end_pst.strftime('%H')}"


# =============================================================================
# Single Hour Export Function (runs in parallel)
# =============================================================================


@app.function(
    image=export_image,
    secrets=[GCS_SECRET, LANGSMITH_SECRET],
    timeout=3600,  # 1 hour max per export
    retries=2,
    max_containers=5,  # Limit concurrent executions to avoid rate limiting
)
def export_single_hour(
    project_id: str,
    project_name: str,
    start_time: datetime,
    end_time: datetime,
    bucket_name: str,
) -> Dict[str, Any]:
    """
    Export a single hour of traces to GCS.

    This function is designed to run in parallel via Modal's starmap.

    Args:
        project_id: LangSmith project ID
        project_name: Project name for path organization
        start_time: Hour start time (timezone-aware)
        end_time: Hour end time (timezone-aware)
        bucket_name: GCS bucket name

    Returns:
        Export result dictionary with status, time_range, export_id, etc.
    """
    import time

    import requests

    from src.core.gcs import check_gcs_export_completed

    # Get credentials from environment
    api_key = os.environ.get("LANGSMITH_API_KEY")
    gcs_access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    gcs_secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")
    tenant_id = os.environ.get("PROD_WORKSPACE_ID")

    time_range_str = format_time_range(start_time)
    print(f"[{time_range_str}] Starting export for {project_name}")

    result_base = {
        "time_range": time_range_str,
        "start_time": start_time.isoformat(),
        "end_time": end_time.isoformat(),
        "project_name": project_name,
    }

    if not api_key:
        print(f"[{time_range_str}] ERROR: LANGSMITH_API_KEY not set")
        return {**result_base, "status": "error", "error": "LANGSMITH_API_KEY not set"}
    if not gcs_access_key or not gcs_secret_key:
        print(f"[{time_range_str}] ERROR: GCS credentials not set")
        return {**result_base, "status": "error", "error": "GCS credentials not set"}

    # Check if already exported using shared utility
    gcs_prefix = f"langsmith-traces/production/{project_name}/{time_range_str}"
    print(f"[{time_range_str}] Checking if already exported at {gcs_prefix}")
    check_result = check_gcs_export_completed(
        bucket_name=bucket_name,
        prefix=gcs_prefix,
        api_key=api_key,
        tenant_id=tenant_id,
        gcs_access_key=gcs_access_key,
        gcs_secret_key=gcs_secret_key,
    )

    if check_result["exists"] and check_result["verified"]:
        export_id = check_result.get("export_id", "?")
        print(
            f"[{time_range_str}] Already exported (verified), export_id={export_id[:8]}..."
        )
        return {
            **result_base,
            "status": "already_exported",
            "export_id": export_id,
            "verified": True,
        }
    elif check_result["exists"] and not check_result["verified"]:
        # Files exist but not verified - will re-export
        statuses = check_result.get("statuses", {})
        print(
            f"[{time_range_str}] Files exist but no Completed export {statuses}, re-exporting"
        )

    # Create or find destination
    headers = get_langsmith_headers(api_key)
    print(f"[{time_range_str}] Getting/creating destination")
    dest_id = get_or_create_destination(
        bucket_name=bucket_name,
        prefix=gcs_prefix,
        display_name=f"Export {project_name} {time_range_str}",
        api_key=api_key,
        gcs_access_key=gcs_access_key,
        gcs_secret_key=gcs_secret_key,
    )

    if not dest_id:
        print(f"[{time_range_str}] ERROR: Failed to create destination")
        return {
            **result_base,
            "status": "error",
            "error": "Failed to create destination",
        }

    print(f"[{time_range_str}] Using destination {dest_id[:8]}...")

    # Create export job
    try:
        url = "https://api.smith.langchain.com/api/v1/bulk-exports"
        payload = {
            "bulk_export_destination_id": dest_id,
            "session_id": project_id,
            "start_time": start_time.astimezone(timezone.utc).isoformat(),
            "end_time": end_time.astimezone(timezone.utc).isoformat(),
        }

        print(f"[{time_range_str}] Creating export job")
        response = requests.post(url, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        export = response.json()
        export_id = export["id"]
        print(f"[{time_range_str}] Export job created: {export_id[:8]}...")
    except Exception as e:
        print(f"[{time_range_str}] ERROR: Failed to create export: {e}")
        return {
            **result_base,
            "status": "error",
            "error": f"Failed to create export: {e}",
        }

    # Wait for completion (poll every 30s, max 60 minutes)
    print(f"[{time_range_str}] Waiting for export to complete...")
    poll_count = 0
    for _ in range(120):
        time.sleep(30)
        poll_count += 1

        try:
            status_url = (
                f"https://api.smith.langchain.com/api/v1/bulk-exports/{export_id}"
            )
            status_response = requests.get(status_url, headers=headers, timeout=30)
            status_response.raise_for_status()
            status = status_response.json()
            current_status = status.get("status", "Unknown")

            if poll_count % 4 == 0:  # Log every 2 minutes
                print(f"[{time_range_str}] Poll #{poll_count}: status={current_status}")

            if current_status == "Completed":
                print(f"[{time_range_str}] Export completed successfully")
                return {
                    **result_base,
                    "status": "completed",
                    "export_id": export_id,
                    "gcs_path": f"gs://{bucket_name}/{gcs_prefix}/",
                }
            elif current_status in ["Failed", "Cancelled"]:
                print(f"[{time_range_str}] Export {current_status}")
                return {
                    **result_base,
                    "status": "failed",
                    "error": current_status,
                    "export_id": export_id,
                }
        except Exception as e:
            print(f"[{time_range_str}] Error checking status: {e}")
            # Continue polling

    print(f"[{time_range_str}] Export timed out after {poll_count} polls")
    return {**result_base, "status": "timeout", "export_id": export_id}


def get_or_create_destination(
    bucket_name: str,
    prefix: str,
    display_name: str,
    api_key: str,
    gcs_access_key: str,
    gcs_secret_key: str,
) -> Optional[str]:
    """
    Get existing or create new export destination.

    Checks for exact match first, then creates new destination.
    """
    import re

    import requests

    headers = get_langsmith_headers(api_key)

    # List existing destinations to check for exact match
    list_url = "https://api.smith.langchain.com/api/v1/bulk-exports/destinations"
    response = requests.get(list_url, headers=headers, timeout=30)
    response.raise_for_status()
    destinations = response.json()

    # Check for exact existing match (same bucket AND prefix)
    for dest in destinations:
        config = dest.get("config", {})
        if (
            config.get("bucket_name") == bucket_name
            and config.get("prefix") == prefix
            and config.get("endpoint_url") == "https://storage.googleapis.com"
        ):
            return dest["id"]

    # Sanitize display name - must match pattern: ^[a-zA-Z0-9\-_ ']+$
    safe_display_name = re.sub(r"[^a-zA-Z0-9\-_ ']", "-", display_name)

    # Create new destination
    payload = {
        "destination_type": "s3",
        "display_name": safe_display_name,
        "config": {
            "bucket_name": bucket_name,
            "prefix": prefix,
            "endpoint_url": "https://storage.googleapis.com",
            "include_bucket_in_prefix": True,
        },
        "credentials": {
            "access_key_id": gcs_access_key,
            "secret_access_key": gcs_secret_key,
        },
    }

    response = requests.post(list_url, headers=headers, json=payload, timeout=60)
    if not response.ok:
        print(f"Error creating destination: {response.status_code} - {response.text}")
        return None
    return response.json()["id"]


# =============================================================================
# Stage 1: Export Traces from LangSmith to GCS (Parallel)
# =============================================================================


@app.function(
    image=export_image,
    secrets=[GCS_SECRET, LANGSMITH_SECRET],
    timeout=7200,  # 2 hours max
    schedule=modal.Cron("0 */6 * * *"),  # Every 6 hours: 00:00, 06:00, 12:00, 18:00
)
def export_traces_cron(
    lookback_hours: int = LOOKBACK_HOURS,
    project_filter: Optional[str] = None,
    max_concurrent: int = MAX_CONCURRENT_EXPORTS,
) -> Dict[str, Any]:
    """
    Export production traces from LangSmith to GCS with parallel execution.

    Runs every 6 hours and exports the last 24 hours of traces.
    Uses Modal's starmap for concurrent exports and shared GCS utilities
    for proper export_id verification.

    Args:
        lookback_hours: Number of hours to look back (default: 24)
        project_filter: Optional project name to filter (e.g., "longcut-web" or "longcut")
        max_concurrent: Maximum concurrent exports (default: 5)

    Returns:
        Summary of export results for each project
    """
    import pytz

    print("=" * 80)
    print("TRACE EXPORT CRON JOB (PARALLEL)")
    print(f"Started at: {datetime.now(timezone.utc).isoformat()}")
    print(f"Max concurrent exports: {max_concurrent}")
    print("=" * 80)

    # Use configured projects, optionally filtered
    if project_filter:
        projects = [p for p in PROJECTS if p["name"] == project_filter]
        if not projects:
            print(f"Error: Project '{project_filter}' not found in PROJECTS config")
            return {"error": f"Project '{project_filter}' not found"}
    else:
        projects = PROJECTS

    # Calculate time window (PST timezone for consistency)
    # End 1 hour before current time to ensure we only export completed hours
    tz = pytz.timezone("America/Los_Angeles")
    now = datetime.now(tz)
    current_hour_start = now.replace(minute=0, second=0, microsecond=0)
    end_date = current_hour_start - timedelta(hours=1)
    start_date = end_date - timedelta(hours=lookback_hours)

    print(f"Current time: {now.strftime('%Y-%m-%d %H:%M:%S')} PST")
    print(
        f"Current hour: {current_hour_start.strftime('%Y-%m-%d %H:00')} - {(current_hour_start + timedelta(hours=1)).strftime('%H:00')} (excluded, incomplete)"
    )
    print(
        f"Processing range: {start_date.strftime('%Y-%m-%d %H:00')} to {end_date.strftime('%Y-%m-%d %H:00')} PST ({lookback_hours} hours)"
    )
    print(f"Projects: {[p['name'] for p in projects]}")
    print()

    all_results = {}

    for project in projects:
        project_name = project["name"]
        project_id = project["id"]

        if not project_id:
            print(f"Skipping {project_name}: No project ID configured")
            all_results[project_name] = {"status": "skipped", "reason": "no_project_id"}
            continue

        print(f"\n{'=' * 60}")
        print(f"Exporting: {project_name}")
        print(f"Project ID: {project_id}")
        print("=" * 60)

        # Generate all hourly ranges
        hourly_ranges = generate_hourly_ranges(start_date, end_date)
        print(f"Total hours to check: {len(hourly_ranges)}")

        # Prepare arguments for parallel execution
        export_args = [
            (project_id, project_name, start_time, end_time, TRACE_BUCKET)
            for start_time, end_time in hourly_ranges
        ]

        # Execute exports in parallel using Modal's starmap
        print(f"Starting parallel exports ({max_concurrent} concurrent)...")
        results = {
            "completed": 0,
            "already_exported": 0,
            "skipped": 0,
            "failed": 0,
            "details": [],
        }

        try:
            # Use starmap for parallel execution
            for result in export_single_hour.starmap(
                export_args,
                order_outputs=False,  # Process as they complete
            ):
                status = result.get("status", "unknown")
                time_range = result.get("time_range", "?")

                if status == "completed":
                    results["completed"] += 1
                    print(f"  ✓ Completed: {time_range}")
                elif status == "already_exported":
                    results["already_exported"] += 1
                    export_id = result.get("export_id", "?")[:8]
                    print(f"  ⊙ Already exported: {time_range} ({export_id}...)")
                elif status == "skipped":
                    results["skipped"] += 1
                    print(f"  ⊘ Skipped (no runs): {time_range}")
                else:
                    results["failed"] += 1
                    error = result.get("error", "unknown")
                    print(f"  ✗ Failed: {time_range} - {error}")

                results["details"].append(result)

        except Exception as e:
            print(f"Error during parallel export: {e}")
            results["error"] = str(e)

        results["status"] = "completed"
        all_results[project_name] = results

    # Print summary
    print("\n" + "=" * 80)
    print("EXPORT SUMMARY")
    print("=" * 80)
    for project_name, result in all_results.items():
        if result.get("status") == "completed":
            completed = result.get("completed", 0)
            already = result.get("already_exported", 0)
            skipped = result.get("skipped", 0)
            failed = result.get("failed", 0)
            print(
                f"  {project_name}: {completed} new, {already} already exported, "
                f"{skipped} skipped, {failed} failed"
            )
        else:
            print(f"  {project_name}: {result.get('status', 'unknown')}")

    return all_results


# =============================================================================
# Stage 2: Extract Conversations from Exported Traces
# =============================================================================


@app.function(
    image=trace_image,
    secrets=[GCS_SECRET],
    timeout=7200,  # 2 hours max
    # schedule=modal.Cron(
    #     "30 */6 * * *"
    # ),  # 30 min after export: 00:30, 06:30, 12:30, 18:30
)
def extract_conversations_cron(
    lookback_hours: int = LOOKBACK_HOURS,
    min_turns: int = 1,
) -> Dict[str, Any]:
    """
    Extract conversations from exported traces.

    Runs 30 minutes after the export job (to allow exports to complete).
    Uses _SUCCESS markers to skip already-processed hours.

    Args:
        lookback_hours: Number of hours to look back (default: 24)
        min_turns: Minimum turns per conversation (default: 1)

    Returns:
        Summary of extraction results for each project
    """
    import pytz

    from src.workers.conversation_extraction import (
        generate_hour_partitions,
        get_completed_hours,
        process_hour_partition,
    )

    print("=" * 80)
    print("CONVERSATION EXTRACTION CRON JOB")
    print(f"Started at: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    # Use configured projects
    projects = [p["name"] for p in PROJECTS if p["id"]]

    # Calculate time window
    # End 1 hour before current time to ensure we only process completed hours
    tz = pytz.timezone("America/Los_Angeles")
    now = datetime.now(tz)
    current_hour_start = now.replace(minute=0, second=0, microsecond=0)
    end_date = current_hour_start - timedelta(hours=1)
    start_date = end_date - timedelta(hours=lookback_hours)

    print(f"Current time: {now.strftime('%Y-%m-%d %H:%M:%S')} PST")
    print(
        f"Current hour: {current_hour_start.strftime('%Y-%m-%d %H:00')} - {(current_hour_start + timedelta(hours=1)).strftime('%H:00')} (excluded, incomplete)"
    )
    print(
        f"Processing range: {start_date.strftime('%Y-%m-%d %H:00')} to {end_date.strftime('%Y-%m-%d %H:00')} PST ({lookback_hours} hours)"
    )
    print(f"Projects: {projects}")
    print()

    results = {}

    for project_name in projects:
        print(f"\n{'=' * 60}")
        print(f"Extracting: {project_name}")
        print("=" * 60)

        try:
            # Generate all hour partitions
            all_hours = generate_hour_partitions(start_date, end_date)
            print(f"Total hours in window: {len(all_hours)}")

            # Get already completed hours
            completed_hours = set(get_completed_hours.local(project_name))
            print(f"Already completed: {len(completed_hours)}")

            # Filter to unprocessed hours
            hours_to_process = [h for h in all_hours if h not in completed_hours]
            print(f"Hours to process: {len(hours_to_process)}")

            if not hours_to_process:
                results[project_name] = {
                    "status": "complete",
                    "processed": 0,
                    "skipped": len(completed_hours),
                }
                continue

            # Process each hour
            processed = 0
            failed = 0

            for hour_path in hours_to_process:
                try:
                    result = process_hour_partition.local(
                        project_name=project_name,
                        hour_path=hour_path,
                        min_turns=min_turns,
                        only_successful=False,
                    )

                    if result["status"] == "success":
                        processed += 1
                        print(
                            f"  Processed: {hour_path} ({result['conversations_count']} conversations)"
                        )
                    else:
                        failed += 1
                        print(
                            f"  Failed: {hour_path} - {result.get('error', 'unknown')}"
                        )

                except Exception as e:
                    failed += 1
                    print(f"  Error: {hour_path} - {e}")

            results[project_name] = {
                "status": "complete",
                "processed": processed,
                "failed": failed,
                "skipped": len(completed_hours),
            }

        except Exception as e:
            print(f"Error processing {project_name}: {e}")
            results[project_name] = {"status": "error", "error": str(e)}

    print("\n" + "=" * 80)
    print("EXTRACTION SUMMARY")
    print("=" * 80)
    for project_name, result in results.items():
        status = result.get("status", "unknown")
        if status == "complete":
            processed = result.get("processed", 0)
            skipped = result.get("skipped", 0)
            failed = result.get("failed", 0)
            print(
                f"  {project_name}: {processed} processed, {skipped} skipped, {failed} failed"
            )
        else:
            print(f"  {project_name}: {status}")

    return results


# =============================================================================
# Combined Job (Export + Extract)
# =============================================================================


@app.function(
    image=export_image,
    secrets=[GCS_SECRET, LANGSMITH_SECRET],
    timeout=14400,  # 4 hours max
)
def run_full_pipeline(
    lookback_hours: int = LOOKBACK_HOURS,
    min_turns: int = 1,
    max_concurrent: int = MAX_CONCURRENT_EXPORTS,
) -> Dict[str, Any]:
    """
    Run the full pipeline: export traces then extract conversations.

    This is useful for manual runs or backfills.

    Args:
        lookback_hours: Number of hours to look back
        min_turns: Minimum turns per conversation
        max_concurrent: Maximum concurrent exports

    Returns:
        Combined results from both stages
    """
    print("=" * 80)
    print("FULL TRACE PIPELINE")
    print("=" * 80)

    # Stage 1: Export
    print("\n>>> STAGE 1: Export Traces (Parallel)")
    export_results = export_traces_cron.local(
        lookback_hours=lookback_hours,
        max_concurrent=max_concurrent,
    )

    # Stage 2: Extract
    print("\n>>> STAGE 2: Extract Conversations")
    extract_results = extract_conversations_cron.local(
        lookback_hours=lookback_hours,
        min_turns=min_turns,
    )

    return {
        "export": export_results,
        "extract": extract_results,
    }
