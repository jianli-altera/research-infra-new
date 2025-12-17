"""
Modal worker for generating metadata.json files for each trace.

Reads trace metadata parquet files and creates a metadata.json file
under each trace's directory in trace_init_data.

Input:
    gs://shortcut-training-data/langsmith-traces/trace_init_data/trace_metadata/{date}.parquet

Output:
    gs://shortcut-training-data/langsmith-traces/trace_init_data/{date}/{trace_id}/metadata.json

Each metadata.json contains:
    - trace_id: str
    - user_id: str
    - user_plan: str ("free", "shortcut-pro", enterprise plan_id, etc.)
    - start_time: str
    - run_name: str
    - has_first_query: bool
    - has_checkpoint: bool
    - has_attachments: bool
    - attachment_count: int

Usage:
    # Single date
    modal run --env longdev data-pipeline/src/workers/trace_metadata_json_worker.py --date 2025-12-04

    # Date range
    modal run --env longdev data-pipeline/src/workers/trace_metadata_json_worker.py \\
        --start-date 2025-12-01 --end-date 2025-12-04

    # Custom batch size (default 500 traces per worker)
    modal run --env longdev data-pipeline/src/workers/trace_metadata_json_worker.py \\
        --date 2025-12-04 --batch-size 1000

    # Dry run (show what would be processed)
    modal run --env longdev data-pipeline/src/workers/trace_metadata_json_worker.py \\
        --date 2025-12-04 --dry-run
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List

import modal

if TYPE_CHECKING:
    pass

# Modal app for metadata JSON generation
app = modal.App("trace-metadata-json-worker")

# Create image with all required dependencies
metadata_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
    "pyarrow>=14.0.0",
    "requests>=2.31.0",
)

# GCS bucket
TRACE_BUCKET = "shortcut-training-data"

# Input path for trace metadata parquet files
TRACE_METADATA_PATH = "langsmith-traces/trace_init_data/trace_metadata"

# Output base path for trace init data
TRACE_INIT_BASE_PATH = "langsmith-traces/trace_init_data"

# Combined secret for GCS access
DATA_PIPELINE_SECRET = modal.Secret.from_name(
    "data-pipeline-secret-prod-data",
    required_keys=[
        "GCS_ACCESS_KEY_ID",
        "GCS_SECRET_ACCESS_KEY",
    ],
)

# Number of traces per batch for parallel processing
BATCH_SIZE = 500


def upload_to_gcs(
    data: bytes,
    bucket_name: str,
    blob_path: str,
    access_key: str,
    secret_key: str,
    content_type: str = "application/json",
):
    """Upload binary data to GCS using HMAC authentication."""
    import base64
    import hashlib
    import hmac
    from datetime import datetime, timezone

    import requests

    # GCS XML API endpoint
    host = "storage.googleapis.com"
    url = f"https://{host}/{bucket_name}/{blob_path}"

    # Current time in HTTP format
    date_str = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")

    # String to sign for HMAC
    string_to_sign = f"PUT\n\n{content_type}\n{date_str}\n/{bucket_name}/{blob_path}"

    # Create signature
    signature = base64.b64encode(
        hmac.new(
            secret_key.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            hashlib.sha1,
        ).digest()
    ).decode("utf-8")

    # Headers
    headers = {
        "Date": date_str,
        "Content-Type": content_type,
        "Authorization": f"AWS {access_key}:{signature}",
    }

    # Upload
    response = requests.put(url, data=data, headers=headers)
    response.raise_for_status()


@app.function(
    image=metadata_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=600,  # 10 min per batch
    memory=2048,
    retries=2,
)
def process_trace_batch(
    traces: List[Dict],
    date_str: str,
) -> Dict[str, Any]:
    """
    Process a batch of traces and upload metadata.json files.

    Args:
        traces: List of trace metadata dicts
        date_str: Date string for logging

    Returns:
        Dict with processing results
    """
    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "error": "GCS credentials not found",
            "json_files_created": 0,
            "skipped": 0,
        }

    json_files_created = 0
    skipped = 0
    errors = []

    for trace in traces:
        trace_id = trace["trace_id"]

        # Create metadata JSON
        metadata = {
            "trace_id": trace_id,
            "user_id": trace.get("user_id") or "",
            "user_plan": trace.get("user_plan") or "free",
            "start_time": trace.get("start_time") or "",
            "run_name": trace.get("run_name") or "",
            "has_first_query": bool(trace.get("has_first_query")),
            "has_checkpoint": bool(trace.get("has_checkpoint")),
            "has_attachments": bool(trace.get("has_attachments")),
            "attachment_count": int(trace.get("attachment_count") or 0),
        }

        try:
            # Create JSON content
            json_content = json.dumps(metadata, indent=2, ensure_ascii=False)

            # Upload to GCS - use date_str (partition date) for path
            output_path = f"{TRACE_INIT_BASE_PATH}/{date_str}/{trace_id}/metadata.json"
            upload_to_gcs(
                data=json_content.encode("utf-8"),
                bucket_name=TRACE_BUCKET,
                blob_path=output_path,
                access_key=access_key,
                secret_key=secret_key,
                content_type="application/json",
            )
            json_files_created += 1

        except Exception as e:
            errors.append(
                {
                    "trace_id": trace_id,
                    "error": str(e),
                }
            )
            skipped += 1

    return {
        "status": "success",
        "json_files_created": json_files_created,
        "skipped": skipped,
        "errors": errors if errors else None,
    }


@app.function(
    image=metadata_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=3600,  # 1 hour for orchestration
    memory=4096,
)
def generate_metadata_json_for_date(
    date_str: str,
) -> Dict[str, Any]:
    """
    Generate metadata.json files for all traces on a given date.

    Reads the trace metadata parquet file, splits into batches, and
    processes batches in parallel.

    Args:
        date_str: Date string (e.g., '2025-11-24')

    Returns:
        Dict with processing results
    """
    import duckdb

    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "date": date_str,
            "error": "GCS credentials not found",
        }

    print(f"[{date_str}] Starting metadata.json generation")

    try:
        con = duckdb.connect(":memory:")
        con.execute(f"""
            SET s3_endpoint='storage.googleapis.com';
            SET s3_access_key_id='{access_key}';
            SET s3_secret_access_key='{secret_key}';
            SET s3_url_style='path';
            SET s3_use_ssl=true;
        """)

        # Read the trace metadata parquet file for this date
        metadata_path = f"s3://{TRACE_BUCKET}/{TRACE_METADATA_PATH}/{date_str}.parquet"

        try:
            result = con.execute(f"""
                SELECT
                    trace_id,
                    user_id,
                    user_plan,
                    start_time,
                    run_name,
                    has_first_query,
                    has_checkpoint,
                    has_attachments,
                    attachment_count
                FROM read_parquet('{metadata_path}')
            """).fetchall()
        except Exception as e:
            if "No files found" in str(e) or "does not exist" in str(e).lower():
                print(f"[{date_str}] No metadata parquet file found for this date")
                con.close()
                return {
                    "status": "success",
                    "date": date_str,
                    "trace_count": 0,
                    "json_files_created": 0,
                    "skipped": 0,
                }
            raise

        con.close()

        if not result:
            print(f"[{date_str}] No traces found in metadata parquet")
            return {
                "status": "success",
                "date": date_str,
                "trace_count": 0,
                "json_files_created": 0,
                "skipped": 0,
            }

        # Convert to list of dicts
        traces = []
        for row in result:
            (
                trace_id,
                user_id,
                user_plan,
                start_time,
                run_name,
                has_first_query,
                has_checkpoint,
                has_attachments,
                attachment_count,
            ) = row
            traces.append(
                {
                    "trace_id": trace_id,
                    "user_id": user_id,
                    "user_plan": user_plan,
                    "start_time": str(start_time) if start_time else "",
                    "run_name": run_name,
                    "has_first_query": has_first_query,
                    "has_checkpoint": has_checkpoint,
                    "has_attachments": has_attachments,
                    "attachment_count": attachment_count,
                }
            )

        print(
            f"[{date_str}] Found {len(traces)} traces, splitting into batches of {BATCH_SIZE}"
        )

        # Split into batches
        batches = [
            traces[i : i + BATCH_SIZE] for i in range(0, len(traces), BATCH_SIZE)
        ]
        print(f"[{date_str}] Created {len(batches)} batches")

        # Process batches in parallel
        total_json_created = 0
        total_skipped = 0
        all_errors = []

        for batch_result in process_trace_batch.map(
            batches,
            [date_str] * len(batches),
        ):
            if batch_result["status"] == "success":
                total_json_created += batch_result.get("json_files_created", 0)
                total_skipped += batch_result.get("skipped", 0)
                if batch_result.get("errors"):
                    all_errors.extend(batch_result["errors"])
            else:
                print(f"[{date_str}] Batch error: {batch_result.get('error')}")

        print(
            f"[{date_str}] Created {total_json_created} metadata.json files, "
            f"skipped {total_skipped}"
        )

        return {
            "status": "success",
            "date": date_str,
            "trace_count": len(traces),
            "json_files_created": total_json_created,
            "skipped": total_skipped,
            "errors": all_errors if all_errors else None,
        }

    except Exception as e:
        import traceback

        error_trace = traceback.format_exc()
        print(f"[{date_str}] Error: {e}")
        return {
            "status": "error",
            "date": date_str,
            "error": str(e),
            "traceback": error_trace,
        }


def generate_date_range(
    start_date: datetime,
    end_date: datetime,
) -> List[str]:
    """Generate list of date strings for date range."""
    from datetime import timedelta

    dates = []
    current = start_date

    while current <= end_date:
        dates.append(current.strftime("%Y-%m-%d"))
        current += timedelta(days=1)

    return dates


@app.local_entrypoint()
def main(
    date: str = None,
    start_date: str = None,
    end_date: str = None,
    batch_size: int = 500,
    dry_run: bool = False,
):
    """
    Generate metadata.json files for each trace.

    Reads trace metadata parquet files and creates a metadata.json file
    in each trace's directory under trace_init_data.

    Usage:
        # Single date
        modal run --env longdev data-pipeline/src/workers/trace_metadata_json_worker.py --date 2025-11-24

        # Date range
        modal run --env longdev data-pipeline/src/workers/trace_metadata_json_worker.py --start-date 2025-11-20 --end-date 2025-11-24

        # Custom batch size (default 500)
        modal run --env longdev data-pipeline/src/workers/trace_metadata_json_worker.py --date 2025-11-24 --batch-size 1000

        # Dry run
        modal run --env longdev data-pipeline/src/workers/trace_metadata_json_worker.py --date 2025-11-24 --dry-run
    """
    global BATCH_SIZE
    BATCH_SIZE = batch_size

    # Parse dates
    if date:
        start_dt = datetime.strptime(date, "%Y-%m-%d")
        end_dt = start_dt
    elif start_date and end_date:
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    else:
        print("Error: Must provide --date or --start-date and --end-date")
        return

    print("=" * 80)
    print("GENERATE METADATA.JSON FOR EACH TRACE")
    print("=" * 80)
    print(f"Date range: {start_dt.date()} to {end_dt.date()}")
    print(f"Batch size: {batch_size} traces per worker")
    print()
    print(f"Input: gs://{TRACE_BUCKET}/{TRACE_METADATA_PATH}/{{date}}.parquet")
    print(
        f"Output: gs://{TRACE_BUCKET}/{TRACE_INIT_BASE_PATH}/{{date}}/{{trace_id}}/metadata.json"
    )
    print()

    # Generate all dates
    all_dates = generate_date_range(start_dt, end_dt)
    print(f"Total dates: {len(all_dates)}")

    if dry_run:
        print("\n[DRY RUN] Would process the following dates:")
        for i, d in enumerate(all_dates[:20]):
            print(f"  {i + 1}. {d}")
        if len(all_dates) > 20:
            print(f"  ... and {len(all_dates) - 20} more")
        return

    # Submit workers in parallel (one per date)
    print(f"\nSubmitting {len(all_dates)} workers...")
    print()

    total_traces = 0
    total_json_created = 0
    total_skipped = 0
    errors = []

    for result in generate_metadata_json_for_date.map(all_dates):
        if result["status"] == "success":
            total_traces += result.get("trace_count", 0)
            total_json_created += result.get("json_files_created", 0)
            total_skipped += result.get("skipped", 0)

            if result.get("json_files_created", 0) > 0:
                print(
                    f"  [SUCCESS] {result['date']}: "
                    f"{result['json_files_created']} metadata.json files created"
                )
            if result.get("errors"):
                errors.extend(result["errors"])
        else:
            errors.append(result)
            print(f"  [ERROR] {result['date']}: {result.get('error', 'Unknown error')}")

    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)
    print(f"Total traces processed: {total_traces}")
    print(f"Total metadata.json files created: {total_json_created}")
    print(f"Total skipped: {total_skipped}")
    if errors:
        print(f"Errors: {len(errors)}")
    print(f"\nOutput: gs://{TRACE_BUCKET}/{TRACE_INIT_BASE_PATH}/")
