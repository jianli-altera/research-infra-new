#!/usr/bin/env python3
"""
Conversation Extraction - Modal jobs for extracting conversations from traces.

This module processes exported LangSmith traces (Parquet) and extracts
structured conversations suitable for fine-tuning or analysis.

Input:  gs://{INPUT_BUCKET}/langsmith-traces/production/{project}/{hour}/*.parquet
Output: gs://{OUTPUT_BUCKET}/conversation-history/production/{project}/conversations/{date}/{hour}.parquet

Features:
- Distributed processing via Modal's map() for parallel execution
- Idempotent: skips hours with _SUCCESS markers
- Uses maximal sequence detection to find complete conversations

Usage:
    # Run extraction for a project (from data-pipeline/ directory)
    cd data-pipeline && modal run -m workers.modal.conversation_extraction::run_extraction \\
        --project-name longcut-web \\
        --start-date 2025-11-25 \\
        --end-date 2025-11-26

    # Check completed hours
    cd data-pipeline && modal run -m workers.modal.conversation_extraction::get_completed_hours \\
        --project-name longcut-web
"""

import json
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import modal
import pytz

from src.workers.config import (
    GCS_SECRET,
    INPUT_BUCKET,
    OUTPUT_BUCKET,
    app,
    trace_image,
)

# Import core extraction logic (avoid duplicating code)
from src.core.conversation_extraction import (
    extract_conversations_from_dataframe,
    calculate_statistics,
    conversations_to_parquet_rows,
)


# =============================================================================
# Hour Partition Utilities
# =============================================================================


def generate_hour_partitions(
    start_date: datetime,
    end_date: datetime,
) -> List[str]:
    """
    Generate list of hour partition paths for date range.

    Args:
        start_date: Start datetime (should be timezone-aware, PST)
        end_date: End datetime (should be timezone-aware, PST)

    Returns:
        List of hour paths like ["2025-11-10_00-01", "2025-11-10_01-02", ...]
    """
    hour_paths = []
    current = start_date.replace(minute=0, second=0, microsecond=0)

    while current < end_date:
        # Format: 2025-11-10_11-12 (hour range in PST)
        hour_str = current.strftime("%Y-%m-%d_%H-")
        next_hour = (current.hour + 1) % 24
        hour_str += f"{next_hour:02d}"

        hour_paths.append(hour_str)
        current = current + timedelta(hours=1)

    return hour_paths


# =============================================================================
# Modal Functions
# =============================================================================


@app.function(
    image=trace_image,
    secrets=[GCS_SECRET],
    timeout=300,  # 5 min for listing
)
def get_completed_hours(project_name: str) -> List[str]:
    """
    Get list of hours that have been successfully processed.

    Checks the output bucket for _SUCCESS marker files, which are only written
    after a partition has been fully and successfully processed.

    Uses boto3 for reliable GCS access via S3-compatible API (avoids DuckDB glob issues).

    Returns:
        List of completed hour paths (only those with success markers)
    """
    import boto3
    from botocore.config import Config

    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not access_key or not secret_key:
        return []

    # Use boto3 with GCS S3-compatible endpoint for reliable listing
    # Config matches GCSClient in traces/core/gcs.py
    client = boto3.client(
        "s3",
        endpoint_url="https://storage.googleapis.com",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(
            signature_version="s3v4",
            s3={
                "addressing_style": "path",
                "payload_signing_enabled": False,
            },
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )

    # List success marker files in conversations_job/ directory
    job_prefix = f"conversation-history/production/{project_name}/conversations_job/"

    try:
        completed = []
        paginator = client.get_paginator("list_objects_v2")

        for page in paginator.paginate(Bucket=INPUT_BUCKET, Prefix=job_prefix):
            for obj in page.get("Contents", []):
                key = obj["Key"]
                # Filter for _SUCCESS marker files
                if key.endswith("._SUCCESS"):
                    # Extract hour from path like:
                    # conversation-history/production/longcut-web/conversations_job/2025-11-10/11-12._SUCCESS
                    parts = key.split("/")
                    if len(parts) >= 2:
                        date_part = parts[-2]  # e.g., "2025-11-10"
                        marker_file = parts[-1]  # e.g., "11-12._SUCCESS"
                        hour_part = marker_file.replace(
                            "._SUCCESS", ""
                        )  # e.g., "11-12"
                        completed.append(f"{date_part}_{hour_part}")

        return completed

    except Exception as e:
        # If bucket/prefix doesn't exist, return empty list
        error_str = str(e).lower()
        if (
            "nosuchbucket" in error_str
            or "nosuchkey" in error_str
            or "not found" in error_str
        ):
            return []
        # Log and re-raise other errors
        print(f"Error listing completed hours: {e}")
        raise


@app.function(
    image=trace_image,
    secrets=[GCS_SECRET],
    timeout=1800,  # 30 min per hour-partition
    memory=4096,  # 4GB for DuckDB + pandas
    retries=2,  # Retry on transient failures
)
def process_hour_partition(
    project_name: str,
    hour_path: str,
    min_turns: int = 1,
    only_successful: bool = False,
) -> Dict[str, Any]:
    """
    Process a single hour of traces and extract conversations.

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        hour_path: Hour directory name (e.g., '2025-11-10_11-12')
        min_turns: Minimum number of turns per conversation
        only_successful: Only include successful runs

    Returns:
        Dict with processing results including:
        - status: "success" or "error"
        - hour_path: The processed hour
        - conversations_count: Number of conversations extracted
        - output_path: GCS path where output was written
        - stats: Statistics about the extraction
        - error: Error message if failed
    """
    import duckdb
    import pandas as pd

    # Get GCS credentials from environment (set by Modal secret)
    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": "GCS credentials not found in environment",
        }

    print(f"[{hour_path}] Starting processing for {project_name}")

    try:
        # Load trace data using DuckDB
        df = _load_hour_traces(
            project_name=project_name,
            hour_path=hour_path,
            bucket=INPUT_BUCKET,
            access_key=access_key,
            secret_key=secret_key,
        )

        if df is None or len(df) == 0:
            print(f"[{hour_path}] No data found, skipping")
            return {
                "status": "success",
                "hour_path": hour_path,
                "conversations_count": 0,
                "output_path": None,
                "stats": {"total_conversations": 0, "total_turns": 0},
                "message": "No data found for this hour",
            }

        print(
            f"[{hour_path}] Loaded {len(df)} runs from {df['trace_id'].nunique()} traces"
        )

        # Extract conversations using core library
        conversations = extract_conversations_from_dataframe(
            df=df,
            min_turns=min_turns,
            only_successful=only_successful,
        )

        print(f"[{hour_path}] Extracted {len(conversations)} conversations")

        if len(conversations) == 0:
            return {
                "status": "success",
                "hour_path": hour_path,
                "conversations_count": 0,
                "output_path": None,
                "stats": {"total_conversations": 0, "total_turns": 0},
                "message": "No conversations extracted after filtering",
            }

        # Calculate statistics
        stats = calculate_statistics(conversations)

        # Write output to GCS (same bucket as input)
        output_path = _write_conversations_to_gcs(
            conversations=conversations,
            project_name=project_name,
            hour_path=hour_path,
            bucket=INPUT_BUCKET,
            access_key=access_key,
            secret_key=secret_key,
        )

        print(f"[{hour_path}] Written to {output_path}")

        return {
            "status": "success",
            "hour_path": hour_path,
            "conversations_count": len(conversations),
            "output_path": output_path,
            "stats": stats,
        }

    except Exception as e:
        import traceback

        error_trace = traceback.format_exc()
        print(f"[{hour_path}] Error: {e}")
        print(f"[{hour_path}] {error_trace}")

        return {
            "status": "error",
            "hour_path": hour_path,
            "error": str(e),
            "traceback": error_trace,
        }


@app.function(
    image=trace_image,
    secrets=[GCS_SECRET],
    timeout=600,  # 10 min for manifest update
)
def update_manifest(
    project_name: str,
    results: Dict[str, Any],
) -> str:
    """
    Update the manifest file in GCS with processing results.

    Returns:
        Path to the manifest file
    """
    import tempfile

    import duckdb

    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    manifest = {
        "project_name": project_name,
        "updated_at": datetime.now().isoformat(),
        "total_hours_processed": results.get("processed_hours", 0),
        "total_conversations": results.get("total_conversations", 0),
        "total_turns": results.get("total_turns", 0),
        "total_tokens": results.get("total_tokens", 0),
        "total_cost": results.get("total_cost", 0),
        "failed_hours": results.get("errors", []),
    }

    # Write manifest to temp file
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(manifest, f, indent=2)
        tmp_path = f.name

    # Upload to GCS
    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
        SET s3_region='auto';
    """)

    manifest_path = (
        f"conversation-history/production/{project_name}/_metadata/manifest.json"
    )
    gcs_path = f"s3://{INPUT_BUCKET}/{manifest_path}"

    # Read JSON and write to GCS
    con.execute(f"""
        COPY (SELECT * FROM read_json_auto('{tmp_path}'))
        TO '{gcs_path}'
        (FORMAT JSON)
    """)
    con.close()

    os.unlink(tmp_path)

    return f"gs://{INPUT_BUCKET}/{manifest_path}"


# =============================================================================
# Orchestration
# =============================================================================


def run_extraction(
    project_name: str,
    start_date: datetime,
    end_date: datetime,
    min_turns: int = 1,
    only_successful: bool = False,
    force: bool = False,
    max_workers: int = 100,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """
    Run distributed extraction on Modal.

    By default, skips partitions that have already been successfully processed
    (indicated by _SUCCESS marker files). Use --force to reprocess all partitions.

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        start_date: Start datetime (PST timezone)
        end_date: End datetime (PST timezone)
        min_turns: Minimum turns per conversation
        only_successful: Only include successful runs
        force: If True, reprocess all partitions even if already completed
        max_workers: Maximum concurrent workers
        dry_run: If True, just show what would be processed

    Returns:
        Summary dict with results
    """
    print("=" * 80)
    print("MODAL CONVERSATION EXTRACTION")
    print("=" * 80)
    print(f"Project: {project_name}")
    print(f"Date range: {start_date.date()} to {end_date.date()}")
    print(f"Min turns: {min_turns}")
    print(f"Force reprocess: {force}")
    print(f"Max workers: {max_workers}")
    print()

    # Generate all hour partitions
    all_hours = generate_hour_partitions(start_date, end_date)
    print(f"Total hour partitions: {len(all_hours)}")

    # Check completed hours (unless force reprocessing)
    completed_hours = set()
    if not force:
        print("Checking for already processed hours (looking for _SUCCESS markers)...")
        with app.run():
            completed_hours = set(get_completed_hours.remote(project_name))
        print(f"Already completed: {len(completed_hours)} hours")
    else:
        print("Force mode: will reprocess all partitions")

    # Filter to unprocessed hours (or all hours if force=True)
    hours_to_process = [h for h in all_hours if h not in completed_hours]
    print(f"Hours to process: {len(hours_to_process)}")

    if dry_run:
        print("\n[DRY RUN] Would process the following hours:")
        for i, h in enumerate(hours_to_process[:20]):
            print(f"  {i + 1}. {h}")
        if len(hours_to_process) > 20:
            print(f"  ... and {len(hours_to_process) - 20} more")
        return {
            "status": "dry_run",
            "total_hours": len(all_hours),
            "completed_hours": len(completed_hours),
            "hours_to_process": len(hours_to_process),
        }

    if len(hours_to_process) == 0:
        print("\nNo hours to process!")
        return {
            "status": "complete",
            "total_hours": len(all_hours),
            "completed_hours": len(completed_hours),
            "processed_hours": 0,
        }

    # Submit workers
    print(f"\nSubmitting {len(hours_to_process)} workers to Modal...")
    print()

    results = []
    errors = []

    with app.run():
        # Use map for parallel execution
        # Modal will automatically limit concurrency based on account limits
        for result in process_hour_partition.map(
            [project_name] * len(hours_to_process),
            hours_to_process,
            [min_turns] * len(hours_to_process),
            [only_successful] * len(hours_to_process),
        ):
            if result["status"] == "success":
                results.append(result)
                print(
                    f"  [SUCCESS] {result['hour_path']}: {result['conversations_count']} conversations"
                )
            else:
                errors.append(result)
                print(
                    f"  [ERROR] {result['hour_path']}: {result.get('error', 'Unknown error')}"
                )

    # Aggregate statistics
    total_conversations = sum(r["conversations_count"] for r in results)
    total_turns = sum(r["stats"].get("total_turns", 0) for r in results)
    total_tokens = sum(r["stats"].get("total_tokens", 0) for r in results)
    total_cost = sum(r["stats"].get("total_cost", 0) for r in results)

    print()
    print("=" * 80)
    print("EXTRACTION COMPLETE")
    print("=" * 80)
    print(f"Processed hours: {len(results)}")
    print(f"Failed hours: {len(errors)}")
    print(f"Total conversations: {total_conversations:,}")
    print(f"Total turns: {total_turns:,}")
    if total_tokens > 0:
        print(f"Total tokens: {total_tokens:,}")
    if total_cost > 0:
        print(f"Total cost: ${total_cost:.4f}")

    if errors:
        print("\nFailed hours:")
        for err in errors[:10]:
            print(f"  - {err['hour_path']}: {err.get('error', 'Unknown')}")
        if len(errors) > 10:
            print(f"  ... and {len(errors) - 10} more")

    return {
        "status": "complete",
        "total_hours": len(all_hours),
        "processed_hours": len(results),
        "failed_hours": len(errors),
        "total_conversations": total_conversations,
        "total_turns": total_turns,
        "total_tokens": total_tokens,
        "total_cost": total_cost,
        "errors": [
            {"hour_path": e["hour_path"], "error": e.get("error")} for e in errors
        ],
    }


# =============================================================================
# Helper Functions (private)
# =============================================================================


def _load_hour_traces(
    project_name: str,
    hour_path: str,
    bucket: str,
    access_key: str,
    secret_key: str,
):
    """
    Load traces for a specific hour from GCS using DuckDB.

    Args:
        project_name: Project name
        hour_path: Hour directory (e.g., '2025-11-10_11-12')
        bucket: GCS bucket name
        access_key: GCS HMAC access key
        secret_key: GCS HMAC secret key

    Returns:
        DataFrame with trace runs, or None if no data found
    """
    import duckdb

    con = duckdb.connect(":memory:")

    # Configure DuckDB for GCS (S3-compatible API)
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
        SET s3_region='auto';
    """)

    # Build path to hour directory
    # Input is from langsmith-traces/production/
    # LangSmith exports to: {hour_path}/export_id={uuid}/tenant_id={uuid}/*.parquet
    # Use recursive glob to find all parquet files under the hour directory
    s3_path = f"s3://{bucket}/langsmith-traces/production/{project_name}/{hour_path}/**/*.parquet"

    try:
        query = f"SELECT * FROM read_parquet('{s3_path}')"
        df = con.execute(query).fetchdf()
        con.close()
        return df
    except Exception as e:
        con.close()
        # Check if it's a "no files found" error (expected for some hours)
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return None
        raise


def _write_conversations_to_gcs(
    conversations: List[Dict],
    project_name: str,
    hour_path: str,
    bucket: str,
    access_key: str,
    secret_key: str,
) -> str:
    """
    Write conversations to GCS as a parquet file.

    Output path: gs://{bucket}/conversation-history/production/{project_name}/conversations/{date}/{hour}.parquet
    """
    import tempfile

    import duckdb
    import pandas as pd

    # Parse date from hour_path (e.g., "2025-11-10_11-12" -> "2025-11-10")
    date_part = hour_path.split("_")[0]
    hour_part = hour_path.replace(date_part + "_", "")

    # Build output path
    output_prefix = f"conversation-history/production/{project_name}/conversations/{date_part}/{hour_part}.parquet"

    # Convert conversations to flat rows using core library
    rows = conversations_to_parquet_rows(conversations)

    # Create DataFrame and write to parquet
    df = pd.DataFrame(rows)

    with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as tmp:
        tmp_path = tmp.name
        df.to_parquet(tmp_path, compression="snappy", index=False)

    # Use DuckDB to copy to GCS
    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
        SET s3_region='auto';
    """)

    # Read local parquet and write to GCS
    gcs_path = f"s3://{bucket}/{output_prefix}"
    con.execute(
        f"COPY (SELECT * FROM read_parquet('{tmp_path}')) TO '{gcs_path}' (FORMAT PARQUET, COMPRESSION 'snappy')"
    )

    # Write success marker file to separate conversations_job/ directory
    success_marker_path = f"s3://{bucket}/conversation-history/production/{project_name}/conversations_job/{date_part}/{hour_part}._SUCCESS"
    con.execute(f"COPY (SELECT 1 as done) TO '{success_marker_path}' (FORMAT CSV)")

    con.close()

    # Clean up temp file
    os.unlink(tmp_path)

    return f"gs://{bucket}/{output_prefix}"
