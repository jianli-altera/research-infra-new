"""
Modal worker for downloading checkpoint and initial files from Supabase to GCS.

Reads the extracted trace conversion parquet files, filters for traces
with checkpoints, downloads the checkpoint and initial xlsx files from Supabase,
and uploads them to GCS organized by date and trace_id.

Output structure:
    gs://shortcut-training-data/langsmith-traces/trace_init_data/
    └── {date}/
        └── {trace_id}/
            ├── checkpoint_{first_message_id}.xlsx
            └── initial.xlsx
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List

import modal

if TYPE_CHECKING:
    pass

# Modal app for checkpoint downloading
app = modal.App("checkpoint-downloader")

# Create image with all required dependencies
checkpoint_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
    "pyarrow>=14.0.0",
    "supabase>=2.0.0",
    "requests>=2.31.0",
)

# GCS bucket
TRACE_BUCKET = "shortcut-training-data"

# Input path (trace conversion parquet files)
INPUT_BASE_PATH = "langsmith-traces/trace_conversion"

# Output path for downloaded checkpoints
OUTPUT_BASE_PATH = "langsmith-traces/trace_init_data"

# Supabase bucket for checkpoints
CHECKPOINT_BUCKET = "longcut.blobs"

# Combined secret for GCS and Supabase access
DATA_PIPELINE_SECRET = modal.Secret.from_name(
    "data-pipeline-secret-prod-data",
    required_keys=[
        "GCS_ACCESS_KEY_ID",
        "GCS_SECRET_ACCESS_KEY",
        "SUPABASE_PROJECT_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
    ],
)


@app.function(
    image=checkpoint_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=1800,  # 30 min per hour
    memory=4096,
    retries=1,
    max_containers=100,  # Limit concurrent workers to avoid overwhelming Supabase
)
def download_checkpoints_for_hour(
    project_name: str,
    hour_path: str,
) -> Dict[str, Any]:
    """
    Download checkpoint and initial files for all traces with checkpoints in a given hour.

    Reads from: gs://shortcut-training-data/langsmith-traces/trace_conversion/{project}/{date}/{hour}.parquet
    Writes to: gs://shortcut-training-data/langsmith-traces/init_checkpoints/{date}/{trace_id}/

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        hour_path: Hour path (e.g., '2025-11-24_14-15')

    Returns:
        Dict with processing results
    """
    from supabase import create_client

    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")
    supabase_url = os.environ.get("SUPABASE_PROJECT_URL")
    supabase_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")

    if not all([access_key, secret_key, supabase_url, supabase_key]):
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": "Missing credentials",
        }

    # Parse date from hour_path (e.g., "2025-11-24_14-15" -> "2025-11-24")
    date_str = hour_path.split("_")[0]

    print(f"[{hour_path}] Starting checkpoint download for {project_name}")

    try:
        # Read traces with checkpoints from parquet file
        traces = read_traces_with_checkpoints_for_hour(
            project_name=project_name,
            hour_path=hour_path,
            access_key=access_key,
            secret_key=secret_key,
        )

        print(f"[{hour_path}] Found {len(traces)} traces with checkpoints")

        if len(traces) == 0:
            return {
                "status": "success",
                "hour_path": hour_path,
                "traces_found": 0,
                "checkpoints_downloaded": 0,
                "initials_downloaded": 0,
            }

        # Initialize Supabase client
        supabase = create_client(supabase_url, supabase_key)

        # Download each checkpoint and initial file
        checkpoints_downloaded = 0
        initials_downloaded = 0
        errors = []

        for trace in traces:
            trace_id = trace["trace_id"]
            first_message_id = trace["first_message_id"]
            checkpoint_supabase_path = trace.get("checkpoint_path")

            # Skip if no checkpoint path
            if not checkpoint_supabase_path:
                print(f"  [SKIP] {trace_id} - no checkpoint_path")
                continue

            # Download checkpoint file
            checkpoint_filename = f"checkpoint_{first_message_id}.xlsx"

            checkpoint_data = None
            try:
                checkpoint_data = download_from_supabase(
                    supabase, checkpoint_supabase_path, debug=False
                )

                # If download failed, retry with debug for first 3 failures
                if checkpoint_data is None and len(errors) < 3:
                    print(f"    Retrying with debug for {checkpoint_supabase_path}")
                    checkpoint_data = download_from_supabase(
                        supabase, checkpoint_supabase_path, debug=True
                    )

                if checkpoint_data:
                    output_path = f"{OUTPUT_BASE_PATH}/{date_str}/{trace_id}/{checkpoint_filename}"
                    upload_to_gcs(
                        data=checkpoint_data,
                        bucket_name=TRACE_BUCKET,
                        blob_path=output_path,
                        access_key=access_key,
                        secret_key=secret_key,
                    )
                    checkpoints_downloaded += 1
                else:
                    errors.append(
                        {
                            "trace_id": trace_id,
                            "file": "checkpoint",
                            "error": "Download returned None",
                        }
                    )
            except Exception as e:
                errors.append(
                    {"trace_id": trace_id, "file": "checkpoint", "error": str(e)}
                )

            # Also save checkpoint as initial.xlsx (copy)
            if checkpoint_data:
                try:
                    initial_path = (
                        f"{OUTPUT_BASE_PATH}/{date_str}/{trace_id}/initial.xlsx"
                    )
                    upload_to_gcs(
                        data=checkpoint_data,
                        bucket_name=TRACE_BUCKET,
                        blob_path=initial_path,
                        access_key=access_key,
                        secret_key=secret_key,
                    )
                    initials_downloaded += 1
                except Exception as e:
                    errors.append(
                        {"trace_id": trace_id, "file": "initial", "error": str(e)}
                    )
                print(f"  [OK] {trace_id}")
            else:
                print(f"  [FAIL] {trace_id}")

        print(
            f"[{hour_path}] Downloaded {checkpoints_downloaded} checkpoints, {initials_downloaded} initials"
        )

        return {
            "status": "success",
            "hour_path": hour_path,
            "traces_found": len(traces),
            "checkpoints_downloaded": checkpoints_downloaded,
            "initials_downloaded": initials_downloaded,
            "errors": errors if errors else None,
        }

    except Exception as e:
        import traceback

        error_trace = traceback.format_exc()
        print(f"[{hour_path}] Error: {e}")
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": str(e),
            "traceback": error_trace,
        }


def read_traces_with_checkpoints_for_hour(
    project_name: str,
    hour_path: str,
    access_key: str,
    secret_key: str,
) -> List[Dict]:
    """Read traces with checkpoints from a single hour's parquet file."""
    import duckdb

    # Parse date and hour from hour_path (e.g., "2025-11-24_14-15")
    date_str = hour_path.split("_")[0]
    hour_part = hour_path.replace(date_str + "_", "")

    parquet_path = f"s3://{TRACE_BUCKET}/{INPUT_BASE_PATH}/{project_name}/{date_str}/{hour_part}.parquet"

    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)

    query = f"""
    SELECT trace_id, user_id, first_message_id, checkpoint_path
    FROM read_parquet('{parquet_path}')
    WHERE has_checkpoint = true
    """

    try:
        result = con.execute(query).fetchall()
        con.close()

        traces = []
        for row in result:
            traces.append(
                {
                    "trace_id": row[0],
                    "user_id": row[1],
                    "first_message_id": row[2],
                    "checkpoint_path": row[3],
                }
            )

        return traces

    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return []
        raise


def download_from_supabase(supabase, file_path: str, debug: bool = False) -> bytes:
    """Download file from Supabase storage."""
    import httpx

    try:
        # Get the raw response to debug
        bucket = supabase.storage.from_(CHECKPOINT_BUCKET)

        if debug:
            # Manual download to see raw response
            url = f"{supabase.storage_url}/object/{CHECKPOINT_BUCKET}/{file_path}"
            headers = supabase.storage._client.headers
            print(f"    DEBUG: Downloading from {url}")

            response = httpx.get(url, headers=headers, timeout=30.0)
            print(f"    DEBUG: Status code: {response.status_code}")
            print(
                f"    DEBUG: Content-Type: {response.headers.get('content-type', 'N/A')}"
            )
            print(f"    DEBUG: Content-Length: {len(response.content)} bytes")

            if response.status_code != 200:
                print(f"    DEBUG: Response body: {response.text[:500]}")
                return None

            return response.content
        else:
            response = bucket.download(file_path)
            return response
    except Exception as e:
        # Don't print error for missing initial files (they may not exist)
        if "not found" not in str(e).lower():
            print(f"    Supabase download error for {file_path}: {e}")
            print(f"    Exception type: {type(e).__name__}")
        return None


def upload_to_gcs(
    data: bytes,
    bucket_name: str,
    blob_path: str,
    access_key: str,
    secret_key: str,
):
    """Upload binary data to GCS using HMAC authentication."""
    import hashlib
    import hmac
    import base64
    from datetime import datetime, timezone
    import requests

    # GCS XML API endpoint
    host = "storage.googleapis.com"
    url = f"https://{host}/{bucket_name}/{blob_path}"

    # Current time in HTTP format
    date_str = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")

    # Content type for xlsx
    content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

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


def generate_hour_partitions(
    start_date: datetime,
    end_date: datetime,
    start_hour: int = 0,
    end_hour: int = 23,
) -> List[str]:
    """Generate list of hour partition paths for date range."""
    from datetime import timedelta

    hour_paths = []
    current = start_date

    while current <= end_date:
        for hour in range(start_hour, end_hour + 1):
            next_hour = (hour + 1) % 24
            hour_str = f"{current.strftime('%Y-%m-%d')}_{hour:02d}-{next_hour:02d}"
            hour_paths.append(hour_str)
        current += timedelta(days=1)

    return hour_paths


@app.local_entrypoint()
def main(
    project: str = "longcut-web",
    date: str = None,
    start_date: str = None,
    end_date: str = None,
    start_hour: int = 0,
    end_hour: int = 23,
    dry_run: bool = False,
):
    """
    Download checkpoint and initial files for traces that have checkpoints.

    Usage:
        # Single date, all hours (24 parallel workers)
        modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24

        # Single date, specific hours
        modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24 --start-hour 14 --end-hour 14

        # Date range
        modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --start-date 2025-11-10 --end-date 2025-11-24

        # Different project
        modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24 --project longcut

        # Dry run
        modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24 --dry-run
    """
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
    print("DOWNLOAD CHECKPOINTS AND INITIALS")
    print("=" * 80)
    print(f"Project: {project}")
    print(f"Date range: {start_dt.date()} to {end_dt.date()}")
    print(f"Hours: {start_hour:02d}:00 to {end_hour:02d}:59")
    print()
    print(f"Input: gs://{TRACE_BUCKET}/{INPUT_BASE_PATH}/{project}/")
    print(f"Output: gs://{TRACE_BUCKET}/{OUTPUT_BASE_PATH}/")
    print()

    # Generate all hour partitions
    all_hours = generate_hour_partitions(start_dt, end_dt, start_hour, end_hour)
    print(f"Total hour partitions: {len(all_hours)}")

    if dry_run:
        print("\n[DRY RUN] Would process the following hours:")
        for i, h in enumerate(all_hours[:20]):
            print(f"  {i + 1}. {h}")
        if len(all_hours) > 20:
            print(f"  ... and {len(all_hours) - 20} more")
        return

    # Submit workers in parallel (one per hour)
    print(f"\nSubmitting {len(all_hours)} workers...")
    print()

    total_traces = 0
    total_checkpoints = 0
    total_initials = 0
    errors = []

    for result in download_checkpoints_for_hour.map(
        [project] * len(all_hours),
        all_hours,
    ):
        if result["status"] == "success":
            total_traces += result.get("traces_found", 0)
            total_checkpoints += result.get("checkpoints_downloaded", 0)
            total_initials += result.get("initials_downloaded", 0)
            print(
                f"  [SUCCESS] {result['hour_path']}: "
                f"{result.get('checkpoints_downloaded', 0)} checkpoints, "
                f"{result.get('initials_downloaded', 0)} initials"
            )
            if result.get("errors"):
                errors.extend(result["errors"])
        else:
            errors.append(result)
            print(
                f"  [ERROR] {result['hour_path']}: {result.get('error', 'Unknown error')}"
            )

    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)
    print(f"Total traces with checkpoints: {total_traces}")
    print(f"Total checkpoints downloaded: {total_checkpoints}")
    print(f"Total initials downloaded: {total_initials}")
    if errors:
        print(f"Errors: {len(errors)}")
        print("\nFailed items:")
        for i, err in enumerate(errors, 1):
            if isinstance(err, dict):
                hour = err.get("hour_path", err.get("trace_id", "unknown"))
                error_msg = err.get("error", "Unknown error")
                file_info = err.get("file", "")
                if file_info:
                    print(f"  {i}. {hour} - {file_info}: {error_msg}")
                else:
                    print(f"  {i}. {hour}: {error_msg}")
            else:
                print(f"  {i}. {err}")
    print(f"\nOutput: gs://{TRACE_BUCKET}/{OUTPUT_BASE_PATH}/")
