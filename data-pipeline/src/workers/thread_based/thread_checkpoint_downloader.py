"""
Modal worker for downloading checkpoint and initial files from Supabase to GCS,
organized by thread_id.

Reads the extracted trace conversion parquet files, filters for traces
with checkpoints, downloads the checkpoint and initial xlsx files from Supabase,
and uploads them to GCS organized by thread_id and trace_id.

Output structure:
    gs://shortcut-training-data/langsmith-traces/thread_init_data/
    └── {date}/
        └── {thread_id}/
            └── traces/
                └── {trace_id}/
                    ├── checkpoint_{first_message_id}.xlsx
                    └── initial.xlsx

Usage:
    # Single date, all hours
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_checkpoint_downloader.py --date 2025-11-24

    # Date range
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_checkpoint_downloader.py \\
        --start-date 2025-11-20 --end-date 2025-11-24

    # Dry run
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_checkpoint_downloader.py \\
        --date 2025-11-24 --dry-run
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import modal

# Modal app for checkpoint downloading
app = modal.App("thread-checkpoint-downloader")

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

# Input path (trace conversion parquet files - still uses trace-based input)
INPUT_BASE_PATH = "langsmith-traces/trace_conversion"

# Output path for downloaded checkpoints (thread-based)
OUTPUT_BASE_PATH = "langsmith-traces/thread_init_data"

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


# =============================================================================
# Shared Utilities (to be extracted to shared/ later)
# =============================================================================


def setup_duckdb_gcs(con, access_key: str, secret_key: str) -> None:
    """Configure DuckDB connection for GCS S3-compatible access."""
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)


def generate_hour_partitions(
    start_date: datetime,
    end_date: datetime,
    start_hour: int = 0,
    end_hour: int = 23,
) -> List[str]:
    """Generate list of hour partition paths for date range."""
    hour_paths = []
    current = start_date

    while current <= end_date:
        for hour in range(start_hour, end_hour + 1):
            next_hour = (hour + 1) % 24
            hour_str = f"{current.strftime('%Y-%m-%d')}_{hour:02d}-{next_hour:02d}"
            hour_paths.append(hour_str)
        current += timedelta(days=1)

    return hour_paths


def parse_hour_path(hour_path: str) -> tuple[str, str]:
    """Parse hour_path into date and hour parts."""
    date_str = hour_path.split("_")[0]
    hour_part = hour_path.replace(date_str + "_", "")
    return date_str, hour_part


def upload_to_gcs(
    data: bytes,
    bucket_name: str,
    blob_path: str,
    access_key: str,
    secret_key: str,
    content_type: str = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
):
    """Upload binary data to GCS using HMAC authentication."""
    import requests

    host = "storage.googleapis.com"
    url = f"https://{host}/{bucket_name}/{blob_path}"

    date_str = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")

    string_to_sign = f"PUT\n\n{content_type}\n{date_str}\n/{bucket_name}/{blob_path}"

    signature = base64.b64encode(
        hmac.new(
            secret_key.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            hashlib.sha1,
        ).digest()
    ).decode("utf-8")

    headers = {
        "Date": date_str,
        "Content-Type": content_type,
        "Authorization": f"AWS {access_key}:{signature}",
    }

    response = requests.put(url, data=data, headers=headers)
    response.raise_for_status()


def download_from_supabase(supabase, file_path: str, debug: bool = False) -> bytes:
    """Download file from Supabase storage."""
    import httpx

    try:
        bucket = supabase.storage.from_(CHECKPOINT_BUCKET)

        if debug:
            url = f"{supabase.storage_url}/object/{CHECKPOINT_BUCKET}/{file_path}"
            headers = supabase.storage._client.headers
            print(f"    DEBUG: Downloading from {url}")

            response = httpx.get(url, headers=headers, timeout=30.0)
            print(f"    DEBUG: Status code: {response.status_code}")

            if response.status_code != 200:
                print(f"    DEBUG: Response body: {response.text[:500]}")
                return None

            return response.content
        else:
            response = bucket.download(file_path)
            return response
    except Exception as e:
        if "not found" not in str(e).lower():
            print(f"    Supabase download error for {file_path}: {e}")
        return None


# =============================================================================
# Core Worker Functions
# =============================================================================


def read_traces_with_checkpoints_for_hour(
    project_name: str,
    hour_path: str,
    access_key: str,
    secret_key: str,
) -> List[Dict]:
    """Read traces with checkpoints from a single hour's parquet file.

    Also extracts thread_id from the raw trace data for thread-based organization.
    """
    import duckdb

    date_str, hour_part = parse_hour_path(hour_path)

    # First, get traces with checkpoints from conversion parquet
    parquet_path = f"s3://{TRACE_BUCKET}/{INPUT_BASE_PATH}/{project_name}/{date_str}/{hour_part}.parquet"

    con = duckdb.connect(":memory:")
    setup_duckdb_gcs(con, access_key, secret_key)

    query = f"""
    SELECT trace_id, user_id, first_message_id, checkpoint_path
    FROM read_parquet('{parquet_path}')
    WHERE has_checkpoint = true
    """

    try:
        result = con.execute(query).fetchall()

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

        # Now look up thread_id for each trace from raw parquet
        if traces:
            trace_ids = [t["trace_id"] for t in traces]
            trace_ids_str = ",".join([f"'{tid}'" for tid in trace_ids])

            # Query raw traces to get thread_id
            raw_path = f"gs://{TRACE_BUCKET}/langsmith-traces/production/{project_name}/{hour_path}/**/*.parquet"
            thread_query = f"""
            SELECT
                trace_id,
                json_extract_string(extra, '$.metadata.thread_id') AS thread_id
            FROM read_parquet('{raw_path}', union_by_name=true)
            WHERE trace_id IN ({trace_ids_str})
              AND is_root = true
            """

            try:
                thread_result = con.execute(thread_query).fetchall()
                thread_map = {row[0]: row[1] for row in thread_result}

                # Add thread_id to traces
                for trace in traces:
                    thread_id = thread_map.get(trace["trace_id"])
                    # Fall back to trace_id if no thread_id
                    trace["thread_id"] = thread_id if thread_id else trace["trace_id"]
            except Exception:
                # If raw query fails, use trace_id as fallback
                for trace in traces:
                    trace["thread_id"] = trace["trace_id"]

        con.close()
        return traces

    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return []
        raise


@app.function(
    image=checkpoint_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=1800,  # 30 min per hour
    memory=4096,
    retries=1,
    max_containers=100,
)
def download_checkpoints_for_hour(
    project_name: str,
    hour_path: str,
) -> Dict[str, Any]:
    """
    Download checkpoint and initial files for all traces with checkpoints in a given hour.

    Reads from: gs://shortcut-training-data/langsmith-traces/trace_conversion/{project}/{date}/{hour}.parquet
    Writes to: gs://shortcut-training-data/langsmith-traces/thread_init_data/{date}/{thread_id}/traces/{trace_id}/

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

    date_str, _ = parse_hour_path(hour_path)

    print(f"[{hour_path}] Starting checkpoint download for {project_name}")

    try:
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
                "thread_count": 0,
            }

        supabase = create_client(supabase_url, supabase_key)

        checkpoints_downloaded = 0
        initials_downloaded = 0
        threads_seen = set()
        errors = []

        for trace in traces:
            trace_id = trace["trace_id"]
            thread_id = trace["thread_id"]
            first_message_id = trace["first_message_id"]
            checkpoint_supabase_path = trace.get("checkpoint_path")

            threads_seen.add(thread_id)

            if not checkpoint_supabase_path:
                print(f"  [SKIP] {trace_id} - no checkpoint_path")
                continue

            checkpoint_filename = f"checkpoint_{first_message_id}.xlsx"

            checkpoint_data = None
            try:
                checkpoint_data = download_from_supabase(
                    supabase, checkpoint_supabase_path, debug=False
                )

                if checkpoint_data is None and len(errors) < 3:
                    print(f"    Retrying with debug for {checkpoint_supabase_path}")
                    checkpoint_data = download_from_supabase(
                        supabase, checkpoint_supabase_path, debug=True
                    )

                if checkpoint_data:
                    # Thread-based output path
                    output_path = f"{OUTPUT_BASE_PATH}/{date_str}/{thread_id}/traces/{trace_id}/{checkpoint_filename}"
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
                            "thread_id": thread_id,
                            "file": "checkpoint",
                            "error": "Download returned None",
                        }
                    )
            except Exception as e:
                errors.append(
                    {
                        "trace_id": trace_id,
                        "thread_id": thread_id,
                        "file": "checkpoint",
                        "error": str(e),
                    }
                )

            # Also save checkpoint as initial.xlsx
            if checkpoint_data:
                try:
                    initial_path = f"{OUTPUT_BASE_PATH}/{date_str}/{thread_id}/traces/{trace_id}/initial.xlsx"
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
                        {
                            "trace_id": trace_id,
                            "thread_id": thread_id,
                            "file": "initial",
                            "error": str(e),
                        }
                    )
                print(f"  [OK] {trace_id} -> thread {thread_id}")
            else:
                print(f"  [FAIL] {trace_id}")

        print(
            f"[{hour_path}] Downloaded {checkpoints_downloaded} checkpoints, {initials_downloaded} initials to {len(threads_seen)} threads"
        )

        return {
            "status": "success",
            "hour_path": hour_path,
            "traces_found": len(traces),
            "checkpoints_downloaded": checkpoints_downloaded,
            "initials_downloaded": initials_downloaded,
            "thread_count": len(threads_seen),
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
    Download checkpoint and initial files for traces, organized by thread_id.

    Usage:
        # Single date, all hours
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_checkpoint_downloader.py --date 2025-11-24

        # Date range
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_checkpoint_downloader.py \\
            --start-date 2025-11-10 --end-date 2025-11-24

        # Dry run
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_checkpoint_downloader.py \\
            --date 2025-11-24 --dry-run
    """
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
    print("DOWNLOAD CHECKPOINTS AND INITIALS (THREAD-BASED)")
    print("=" * 80)
    print(f"Project: {project}")
    print(f"Date range: {start_dt.date()} to {end_dt.date()}")
    print(f"Hours: {start_hour:02d}:00 to {end_hour:02d}:59")
    print()
    print(f"Input: gs://{TRACE_BUCKET}/{INPUT_BASE_PATH}/{project}/")
    print(
        f"Output: gs://{TRACE_BUCKET}/{OUTPUT_BASE_PATH}/{{date}}/{{thread_id}}/traces/{{trace_id}}/"
    )
    print()

    all_hours = generate_hour_partitions(start_dt, end_dt, start_hour, end_hour)
    print(f"Total hour partitions: {len(all_hours)}")

    if dry_run:
        print("\n[DRY RUN] Would process the following hours:")
        for i, h in enumerate(all_hours[:20]):
            print(f"  {i + 1}. {h}")
        if len(all_hours) > 20:
            print(f"  ... and {len(all_hours) - 20} more")
        return

    print(f"\nSubmitting {len(all_hours)} workers...")
    print()

    total_traces = 0
    total_checkpoints = 0
    total_initials = 0
    total_threads = 0
    errors = []

    for result in download_checkpoints_for_hour.map(
        [project] * len(all_hours),
        all_hours,
    ):
        if result["status"] == "success":
            total_traces += result.get("traces_found", 0)
            total_checkpoints += result.get("checkpoints_downloaded", 0)
            total_initials += result.get("initials_downloaded", 0)
            total_threads += result.get("thread_count", 0)
            if result.get("checkpoints_downloaded", 0) > 0:
                print(
                    f"  [SUCCESS] {result['hour_path']}: "
                    f"{result.get('checkpoints_downloaded', 0)} checkpoints, "
                    f"{result.get('initials_downloaded', 0)} initials, "
                    f"{result.get('thread_count', 0)} threads"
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
    print(f"Total threads: {total_threads}")
    if errors:
        print(f"Errors: {len(errors)}")
    print(f"\nOutput: gs://{TRACE_BUCKET}/{OUTPUT_BASE_PATH}/")
