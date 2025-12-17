#!/usr/bin/env python3
"""
Benchmark Trace Export - Modal functions for exporting benchmark traces to GCS.

This module provides functions to export benchmark traces from LangSmith to GCS
using the Bulk Export API. It uses Modal secrets for credentials.

Usage:
    # Export a specific benchmark's traces
    cd data-pipeline && modal run -m src.workers.benchmark_export::export_benchmark \
        --benchmark-id benchmark_20251112_071952_6a1abc9b \
        --start-time 2025-11-12T07:00:00Z \
        --end-time 2025-11-12T10:00:00Z

    # Export with custom project
    cd data-pipeline && modal run -m src.workers.benchmark_export::export_benchmark \
        --benchmark-id benchmark_20251112_071952_6a1abc9b \
        --start-time 2025-11-12T07:00:00Z \
        --end-time 2025-11-12T10:00:00Z \
        --project-name longcut-web
"""

import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import modal

from src.workers.config import (
    GCS_SECRET,
    INPUT_BUCKET,
    LANGSMITH_SECRET,
    app,
    trace_image,
)

# Image with all dependencies for export
export_image = trace_image.pip_install("requests")

# GCS endpoint for S3-compatible access
GCS_ENDPOINT = "https://storage.googleapis.com"


def get_langsmith_headers(
    api_key: str, tenant_id: Optional[str] = None
) -> Dict[str, str]:
    """Get headers for LangSmith API requests."""
    headers = {
        "X-API-Key": api_key,
        "Content-Type": "application/json",
    }
    if tenant_id:
        headers["X-Tenant-Id"] = tenant_id
    return headers


def get_or_create_destination(
    bucket_name: str,
    prefix: str,
    display_name: str,
    api_key: str,
    tenant_id: Optional[str],
    gcs_access_key: str,
    gcs_secret_key: str,
) -> Optional[str]:
    """Get existing or create new export destination."""
    import requests

    headers = get_langsmith_headers(api_key, tenant_id)

    # List existing destinations
    list_url = "https://api.smith.langchain.com/api/v1/bulk-exports/destinations"
    response = requests.get(list_url, headers=headers, timeout=30)
    response.raise_for_status()
    destinations = response.json()

    # Check for exact existing match
    for dest in destinations:
        config = dest.get("config", {})
        if (
            config.get("bucket_name") == bucket_name
            and config.get("prefix") == prefix
            and config.get("endpoint_url") == GCS_ENDPOINT
        ):
            return dest["id"]

    # Sanitize display name
    safe_display_name = re.sub(r"[^a-zA-Z0-9\-_ ']", "-", display_name)

    # Create new destination
    payload = {
        "destination_type": "s3",
        "display_name": safe_display_name,
        "config": {
            "bucket_name": bucket_name,
            "prefix": prefix,
            "endpoint_url": GCS_ENDPOINT,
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


def get_project_id(project_name: str, headers: Dict[str, str]) -> str:
    """Get the project ID from project name."""
    import requests

    url = "https://api.smith.langchain.com/api/v1/sessions"
    params = {"name": project_name}
    response = requests.get(url, headers=headers, params=params, timeout=30)
    response.raise_for_status()

    sessions = response.json()
    if not sessions:
        raise ValueError(f"Project '{project_name}' not found")

    return sessions[0]["id"]


@app.function(
    image=export_image,
    secrets=[GCS_SECRET, LANGSMITH_SECRET],
    timeout=7200,  # 2 hours max
)
def export_benchmark(
    benchmark_id: str,
    start_time: str,
    end_time: str,
    project_name: str = "longcut-staging",
    bucket_name: str = INPUT_BUCKET,
    wait_for_completion: bool = True,
    use_staging: bool = True,
) -> Dict[str, Any]:
    """
    Export benchmark traces to GCS.

    Args:
        benchmark_id: Benchmark ID to filter traces (e.g., benchmark_20251112_071952_6a1abc9b)
        start_time: Start time in ISO 8601 format (e.g., 2025-11-12T07:00:00Z)
        end_time: End time in ISO 8601 format (e.g., 2025-11-12T10:00:00Z)
        project_name: LangSmith project name (default: longcut-staging)
        bucket_name: GCS bucket name (default: shortcut-training-data)
        wait_for_completion: Whether to wait for export to complete (default: True)
        use_staging: Use staging workspace (default: True for benchmarks)

    Returns:
        Export result dictionary with status, export_id, gcs_path, etc.

    Note:
        Run with --env longdev to use the correct Modal environment:
        modal run --env longdev -m src.workers.benchmark_export ...
    """
    import requests

    # Get credentials from Modal secrets
    api_key = os.environ.get("LANGSMITH_API_KEY")
    # Use staging workspace for benchmarks by default
    if use_staging:
        tenant_id = os.environ.get("STAGING_WORKSPACE_ID")
    else:
        tenant_id = os.environ.get("PROD_WORKSPACE_ID")
    gcs_access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    gcs_secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not api_key:
        return {"status": "error", "error": "LANGSMITH_API_KEY not set"}
    if not gcs_access_key or not gcs_secret_key:
        return {"status": "error", "error": "GCS credentials not set"}

    # Parse timestamps
    start_dt = datetime.fromisoformat(start_time.replace("Z", "+00:00")).astimezone(
        timezone.utc
    )
    end_dt = datetime.fromisoformat(end_time.replace("Z", "+00:00")).astimezone(
        timezone.utc
    )

    # GCS path: gs://shortcut-training-data/langsmith-traces/benchmark/{benchmark_id}/
    gcs_prefix = f"langsmith-traces/benchmark/{benchmark_id}"

    print("=" * 80)
    print("BENCHMARK TRACE EXPORT TO GCS")
    print("=" * 80)
    print(f"Benchmark ID: {benchmark_id}")
    print(f"Project: {project_name}")
    print(f"Time range: {start_dt.isoformat()} to {end_dt.isoformat()}")
    print(f"GCS Path: gs://{bucket_name}/{gcs_prefix}/")
    print()

    headers = get_langsmith_headers(api_key, tenant_id)

    # Get project ID
    print("Getting project ID...")
    try:
        project_id = get_project_id(project_name, headers)
        print(f"  Project ID: {project_id}")
    except Exception as e:
        return {"status": "error", "error": f"Failed to get project ID: {e}"}

    # Create or get destination
    print(f"Setting up GCS destination: {bucket_name}/{gcs_prefix}")
    dest_id = get_or_create_destination(
        bucket_name=bucket_name,
        prefix=gcs_prefix,
        display_name=f"Benchmark {benchmark_id}",
        api_key=api_key,
        tenant_id=tenant_id,
        gcs_access_key=gcs_access_key,
        gcs_secret_key=gcs_secret_key,
    )

    if not dest_id:
        return {"status": "error", "error": "Failed to create destination"}
    print(f"  Destination ID: {dest_id[:8]}...")

    # Build filter for benchmark
    filter_query = (
        f'and(eq(metadata_key, "client_id"), like(metadata_value, "%{benchmark_id}%"))'
    )
    print(f"Filter: {filter_query}")

    # Create export job
    print("Creating export job...")
    try:
        url = "https://api.smith.langchain.com/api/v1/bulk-exports"
        payload = {
            "bulk_export_destination_id": dest_id,
            "session_id": project_id,
            "start_time": start_dt.isoformat(),
            "end_time": end_dt.isoformat(),
            "filter": filter_query,
        }

        response = requests.post(url, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        export = response.json()
        export_id = export["id"]
        print(f"  Export ID: {export_id}")
    except Exception as e:
        return {"status": "error", "error": f"Failed to create export: {e}"}

    if not wait_for_completion:
        return {
            "status": "started",
            "export_id": export_id,
            "gcs_path": f"gs://{bucket_name}/{gcs_prefix}/",
            "benchmark_id": benchmark_id,
        }

    # Wait for completion
    print("Waiting for export to complete...")
    poll_count = 0
    for _ in range(240):  # Max 2 hours (30s * 240)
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
                print(f"  Poll #{poll_count}: status={current_status}")

            if current_status == "Completed":
                print()
                print("=" * 80)
                print("SUCCESS - Export completed!")
                print("=" * 80)
                print(f"Data exported to: gs://{bucket_name}/{gcs_prefix}/")
                print(f"Export ID: {export_id}")
                return {
                    "status": "completed",
                    "export_id": export_id,
                    "gcs_path": f"gs://{bucket_name}/{gcs_prefix}/",
                    "benchmark_id": benchmark_id,
                }
            elif current_status in ["Failed", "Cancelled"]:
                print(f"Export {current_status}")
                return {
                    "status": "failed",
                    "error": current_status,
                    "export_id": export_id,
                    "benchmark_id": benchmark_id,
                }
        except Exception as e:
            print(f"  Error checking status: {e}")

    return {
        "status": "timeout",
        "export_id": export_id,
        "benchmark_id": benchmark_id,
    }


@app.local_entrypoint()
def main(
    benchmark_id: str,
    start_time: str,
    end_time: str,
    project_name: str = "longcut-staging",
    bucket_name: str = INPUT_BUCKET,
    no_wait: bool = False,
    use_prod: bool = False,
):
    """
    CLI entrypoint for benchmark export.

    Example:
        # Export from staging (default for benchmarks)
        modal run --env longdev -m src.workers.benchmark_export \\
            --benchmark-id benchmark_20251112_071952_6a1abc9b \\
            --start-time 2025-11-12T07:00:00Z \\
            --end-time 2025-11-12T10:00:00Z

        # Export from production
        modal run --env longdev -m src.workers.benchmark_export \\
            --benchmark-id benchmark_20251112_071952_6a1abc9b \\
            --start-time 2025-11-12T07:00:00Z \\
            --end-time 2025-11-12T10:00:00Z \\
            --use-prod
    """
    result = export_benchmark.remote(
        benchmark_id=benchmark_id,
        start_time=start_time,
        end_time=end_time,
        project_name=project_name,
        bucket_name=bucket_name,
        wait_for_completion=not no_wait,
        use_staging=not use_prod,
    )
    print(f"\nResult: {result}")
