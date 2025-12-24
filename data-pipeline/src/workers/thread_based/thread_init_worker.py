"""
Modal worker for creating thread-level init data.

This worker aggregates data at the thread level, extracting:
- The FIRST user query in the thread (earliest trace)
- The INITIAL file for the thread (from the earliest trace with a checkpoint)
- ALL attachments across the thread

This is different from the per-trace workers which organize by thread but still
store data per-trace. This worker creates thread-level summary files.

Output structure:
    gs://shortcut-training-data/langsmith-traces/thread_init_data/
    └── {date}/
        └── {thread_id}/
            ├── thread_info.json           # Thread-level metadata and first query
            ├── initial.xlsx               # Initial file from first trace in thread
            └── attachments/               # ALL attachments from ALL traces in thread
                └── {file_id}.{ext}

thread_info.json contains:
    - thread_id: str
    - user_id: str
    - first_query: str (the first user query that started the thread)
    - first_trace_id: str (trace_id of the first trace in thread)
    - trace_count: int (total traces in thread)
    - trace_ids: list[str] (all trace_ids in order)
    - first_trace_time: str
    - last_trace_time: str
    - has_initial_file: bool
    - attachment_count: int
    - attachments: list[dict] (metadata for all attachments)

Usage:
    # Single date, all hours
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_init_worker.py --date 2025-11-24

    # Date range
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_init_worker.py \\
        --start-date 2025-11-20 --end-date 2025-11-24

    # Dry run
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_init_worker.py \\
        --date 2025-11-24 --dry-run
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import modal

# Modal app for thread init data
app = modal.App("thread-init-worker")

# Create image with all required dependencies
init_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
    "pyarrow>=14.0.0",
    "supabase>=2.0.0",
    "requests>=2.31.0",
)

# GCS bucket
TRACE_BUCKET = "shortcut-training-data"

# Input paths for raw traces
PROJECTS = {
    "longcut": "langsmith-traces/production/longcut",
    "longcut-web": "langsmith-traces/production/longcut-web",
}

# Output path for thread init data
OUTPUT_BASE_PATH = "langsmith-traces/thread_init_data"

# Supabase bucket for checkpoints and attachments
BLOB_BUCKET = "longcut.blobs"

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
# Shared Utilities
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
    content_type: str = "application/json",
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


def download_from_supabase(supabase, file_path: str) -> Optional[bytes]:
    """Download file from Supabase storage."""
    try:
        bucket = supabase.storage.from_(BLOB_BUCKET)
        response = bucket.download(file_path)
        return response
    except Exception as e:
        if "not found" not in str(e).lower():
            print(f"    Supabase download error for {file_path}: {e}")
        return None


def get_content_type(filename: str) -> str:
    """Get MIME content type for a file based on extension."""
    ext = filename.lower().split(".")[-1] if "." in filename else ""
    content_types = {
        "pdf": "application/pdf",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "gif": "image/gif",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "xls": "application/vnd.ms-excel",
        "csv": "text/csv",
        "txt": "text/plain",
        "json": "application/json",
    }
    return content_types.get(ext, "application/octet-stream")


def get_gcs_filename(file_id: str, original_name: str) -> str:
    """Determine the GCS filename for an attachment."""
    if "." in original_name:
        ext = original_name.rsplit(".", 1)[-1].lower()
        return f"{file_id}.{ext}"
    return file_id


# =============================================================================
# Thread Data Extraction
# =============================================================================


def extract_thread_data_for_hour(
    project_name: str,
    hour_path: str,
    access_key: str,
    secret_key: str,
) -> Dict[str, Dict]:
    """
    Extract all thread data for a single hour.

    Returns dict mapping thread_id -> thread_data with:
    - traces: list of trace info sorted by time
    - first_query: the first user query
    - attachments: list of all file uploads
    - checkpoint_info: info about first checkpoint
    """
    import duckdb

    base_path = PROJECTS[project_name]
    partition_path = f"gs://{TRACE_BUCKET}/{base_path}/{hour_path}/**/*.parquet"

    con = duckdb.connect(":memory:")
    setup_duckdb_gcs(con, access_key, secret_key)

    # Query root traces with all needed fields
    # Only include traces that have a thread_id in metadata
    query = f"""
    SELECT
        id,
        trace_id,
        json_extract_string(extra, '$.metadata.thread_id') AS thread_id,
        json_extract_string(extra, '$.metadata.user_id') AS user_id,
        json_extract(inputs, '$.messages[0]') AS first_message,
        json_extract(inputs, '$.file_uploads') AS file_uploads,
        start_time,
        name
    FROM read_parquet('{partition_path}', union_by_name=true)
    WHERE is_root = true
      AND json_extract_string(extra, '$.metadata.thread_id') IS NOT NULL
    ORDER BY start_time
    """

    try:
        result = con.execute(query).fetchall()
        con.close()

        threads: Dict[str, Dict] = {}

        for row in result:
            (
                run_id,
                trace_id,
                thread_id,
                user_id,
                first_message_json,
                file_uploads_json,
                start_time,
                name,
            ) = row

            # Initialize thread if not seen
            if thread_id not in threads:
                threads[thread_id] = {
                    "thread_id": thread_id,
                    "user_id": user_id or "",
                    "traces": [],
                    "first_query": None,
                    "first_query_trace_id": None,
                    "attachments": [],
                    "first_message_id": None,
                }

            thread = threads[thread_id]

            # Add trace info
            trace_info = {
                "run_id": run_id,
                "trace_id": trace_id,
                "start_time": str(start_time) if start_time else "",
                "name": name or "",
            }
            thread["traces"].append(trace_info)

            # Extract first query (from the earliest trace that has one)
            if thread["first_query"] is None and first_message_json:
                try:
                    first_message = json.loads(first_message_json)
                    if isinstance(first_message, dict):
                        additional_kwargs = first_message.get("additional_kwargs") or {}
                        if isinstance(additional_kwargs, dict):
                            user_query = additional_kwargs.get("query", "")
                            if user_query:
                                thread["first_query"] = user_query
                                thread["first_query_trace_id"] = trace_id
                                thread["first_message_id"] = first_message.get("id", "")
                                # Also capture workbook_summary and range_restrictions
                                thread["workbook_summary"] = additional_kwargs.get(
                                    "workbook_summary", ""
                                )
                                thread["range_restrictions"] = additional_kwargs.get(
                                    "range_restrictions", ""
                                )
                except (json.JSONDecodeError, TypeError):
                    pass

            # Extract file uploads (aggregate from all traces)
            if file_uploads_json:
                try:
                    file_uploads = json.loads(file_uploads_json)
                    if isinstance(file_uploads, list):
                        for fu in file_uploads:
                            if isinstance(fu, dict) and fu.get("file_id"):
                                attachment = {
                                    "file_id": fu.get("file_id", ""),
                                    "name": fu.get("name", ""),
                                    "type": fu.get("type", ""),
                                    "mime_type": fu.get("mime_type", ""),
                                    "status": fu.get("status", ""),
                                    "trace_id": trace_id,
                                }
                                thread["attachments"].append(attachment)
                except (json.JSONDecodeError, TypeError):
                    pass

        return threads

    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return {}
        raise


# =============================================================================
# Core Worker Functions
# =============================================================================


@app.function(
    image=init_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=1800,
    memory=4096,
    retries=2,
    max_containers=100,
)
def process_hour_partition(
    project_name: str,
    hour_path: str,
    download_files: bool = True,
) -> Dict[str, Any]:
    """
    Process a single hour and create thread-level init data.

    For each thread found, creates:
    - thread_info.json with first query and metadata
    - initial.xlsx (if checkpoint exists for first trace)
    - attachments/ directory with all thread attachments

    Args:
        project_name: Project name (e.g., 'longcut-web')
        hour_path: Hour directory name (e.g., '2025-11-10_11-12')
        download_files: If True, download initial.xlsx and attachments from Supabase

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

    print(f"[{hour_path}] Extracting thread init data for {project_name}")

    try:
        # Extract thread data
        threads = extract_thread_data_for_hour(
            project_name=project_name,
            hour_path=hour_path,
            access_key=access_key,
            secret_key=secret_key,
        )

        # Filter to threads with valid first query
        valid_threads = {tid: t for tid, t in threads.items() if t.get("first_query")}

        # Identify threads without first query
        threads_without_query = {
            tid: t for tid, t in threads.items() if not t.get("first_query")
        }

        print(
            f"[{hour_path}] Found {len(valid_threads)} threads with first query (out of {len(threads)} total)"
        )
        if threads_without_query:
            print(
                f"[{hour_path}] Threads without first query: {list(threads_without_query.keys())}"
            )

        if not valid_threads:
            return {
                "status": "success",
                "hour_path": hour_path,
                "thread_count": 0,
                "thread_info_uploaded": 0,
                "initials_downloaded": 0,
                "attachments_downloaded": 0,
            }

        supabase = create_client(supabase_url, supabase_key) if download_files else None

        thread_info_uploaded = 0
        initials_downloaded = 0
        attachments_downloaded = 0
        errors = []

        for thread_id, thread in valid_threads.items():
            user_id = thread["user_id"]

            # Sort traces by time
            traces = sorted(thread["traces"], key=lambda t: t["start_time"])
            trace_ids = [t["trace_id"] for t in traces]

            # Track whether initial file exists (determined before building thread_info)
            has_initial_file = False

            # Download initial.xlsx from Supabase (using first_message_id)
            # Do this BEFORE building thread_info so has_initial_file is accurate
            if (
                download_files
                and supabase
                and user_id
                and thread.get("first_message_id")
            ):
                first_message_id = thread["first_message_id"]
                checkpoint_path = f"{user_id}/checkpoint_{first_message_id}.xlsx"

                try:
                    checkpoint_data = download_from_supabase(supabase, checkpoint_path)
                    if checkpoint_data:
                        output_path = (
                            f"{OUTPUT_BASE_PATH}/{date_str}/{thread_id}/initial.xlsx"
                        )
                        upload_to_gcs(
                            data=checkpoint_data,
                            bucket_name=TRACE_BUCKET,
                            blob_path=output_path,
                            access_key=access_key,
                            secret_key=secret_key,
                            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        )
                        initials_downloaded += 1
                        has_initial_file = True
                except Exception as e:
                    errors.append(
                        {
                            "thread_id": thread_id,
                            "file": "initial.xlsx",
                            "error": str(e),
                        }
                    )

            # Build thread_info.json with correct has_initial_file value
            thread_info = {
                "thread_id": thread_id,
                "user_id": user_id,
                "first_query": thread["first_query"],
                "first_trace_id": thread["first_query_trace_id"],
                "first_message_id": thread.get("first_message_id", ""),
                "workbook_summary": thread.get("workbook_summary", ""),
                "range_restrictions": thread.get("range_restrictions", ""),
                "trace_count": len(traces),
                "trace_ids": trace_ids,
                "first_trace_time": traces[0]["start_time"] if traces else "",
                "last_trace_time": traces[-1]["start_time"] if traces else "",
                "has_initial_file": has_initial_file,
                "attachment_count": len(thread["attachments"]),
                "attachments": thread["attachments"],
            }

            # Upload thread_info.json
            try:
                json_content = json.dumps(thread_info, indent=2, ensure_ascii=False)
                output_path = (
                    f"{OUTPUT_BASE_PATH}/{date_str}/{thread_id}/thread_info.json"
                )
                upload_to_gcs(
                    data=json_content.encode("utf-8"),
                    bucket_name=TRACE_BUCKET,
                    blob_path=output_path,
                    access_key=access_key,
                    secret_key=secret_key,
                    content_type="application/json",
                )
                thread_info_uploaded += 1
            except Exception as e:
                errors.append(
                    {
                        "thread_id": thread_id,
                        "file": "thread_info.json",
                        "error": str(e),
                    }
                )

            # Download all attachments for the thread
            if download_files and supabase and user_id:
                for attachment in thread["attachments"]:
                    file_id = attachment["file_id"]
                    original_name = attachment["name"]

                    # Attachment path in Supabase: {user_id}/{file_id}
                    blob_path = f"{user_id}/{file_id}"

                    try:
                        file_data = download_from_supabase(supabase, blob_path)
                        if file_data:
                            gcs_filename = get_gcs_filename(file_id, original_name)
                            content_type = get_content_type(original_name)

                            output_path = f"{OUTPUT_BASE_PATH}/{date_str}/{thread_id}/attachments/{gcs_filename}"
                            upload_to_gcs(
                                data=file_data,
                                bucket_name=TRACE_BUCKET,
                                blob_path=output_path,
                                access_key=access_key,
                                secret_key=secret_key,
                                content_type=content_type,
                            )
                            attachments_downloaded += 1
                    except Exception as e:
                        errors.append(
                            {
                                "thread_id": thread_id,
                                "file": f"attachment/{file_id}",
                                "error": str(e),
                            }
                        )

        print(
            f"[{hour_path}] Uploaded {thread_info_uploaded} thread_info.json, "
            f"{initials_downloaded} initial.xlsx, {attachments_downloaded} attachments"
        )

        return {
            "status": "success",
            "hour_path": hour_path,
            "thread_count": len(valid_threads),
            "thread_info_uploaded": thread_info_uploaded,
            "initials_downloaded": initials_downloaded,
            "attachments_downloaded": attachments_downloaded,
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
    project: str = None,
    date: str = None,
    start_date: str = None,
    end_date: str = None,
    start_hour: int = 0,
    end_hour: int = 23,
    skip_file_download: bool = False,
    dry_run: bool = False,
):
    """
    Create thread-level init data with first query, initial file, and all attachments.

    Usage:
        # Single date, all hours
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_init_worker.py --date 2025-11-24

        # Date range
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_init_worker.py \\
            --start-date 2025-11-20 --end-date 2025-11-24

        # Skip file downloads (just create thread_info.json)
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_init_worker.py \\
            --date 2025-11-24 --skip-file-download

        # Dry run
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_init_worker.py \\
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

    # If no project specified, run both longcut and longcut-web
    projects_to_run = [project] if project else ["longcut", "longcut-web"]

    print("=" * 80)
    print("CREATE THREAD-LEVEL INIT DATA")
    print("=" * 80)
    print(f"Projects: {', '.join(projects_to_run)}")
    print(f"Date range: {start_dt.date()} to {end_dt.date()}")
    print(f"Hours: {start_hour:02d}:00 to {end_hour:02d}:59")
    print(f"Download files: {not skip_file_download}")
    print()
    print("Output structure:")
    print(f"  gs://{TRACE_BUCKET}/{OUTPUT_BASE_PATH}/{{date}}/{{thread_id}}/")
    print("    ├── thread_info.json   (first query, metadata)")
    print("    ├── initial.xlsx       (initial file from first trace)")
    print("    └── attachments/       (all attachments from all traces)")
    print()

    all_hours = generate_hour_partitions(start_dt, end_dt, start_hour, end_hour)
    print(f"Total hour partitions per project: {len(all_hours)}")
    print(f"Total workers to spawn: {len(all_hours) * len(projects_to_run)}")

    if dry_run:
        print("\n[DRY RUN] Would process the following:")
        for proj in projects_to_run:
            print(f"\nProject: {proj}")
            for i, h in enumerate(all_hours[:10]):
                print(f"  {i + 1}. {h}")
            if len(all_hours) > 10:
                print(f"  ... and {len(all_hours) - 10} more")
        return

    print(f"\nSubmitting {len(all_hours) * len(projects_to_run)} workers...")
    print()

    total_threads = 0
    total_thread_info = 0
    total_initials = 0
    total_attachments = 0
    errors = []

    # Build lists for all projects
    all_project_names = []
    all_hour_paths = []
    all_download_flags = []
    for proj in projects_to_run:
        all_project_names.extend([proj] * len(all_hours))
        all_hour_paths.extend(all_hours)
        all_download_flags.extend([not skip_file_download] * len(all_hours))

    for result in process_hour_partition.map(
        all_project_names,
        all_hour_paths,
        all_download_flags,
    ):
        if result["status"] == "success":
            total_threads += result.get("thread_count", 0)
            total_thread_info += result.get("thread_info_uploaded", 0)
            total_initials += result.get("initials_downloaded", 0)
            total_attachments += result.get("attachments_downloaded", 0)
            if result.get("thread_count", 0) > 0:
                print(
                    f"  [SUCCESS] {result['hour_path']}: "
                    f"{result.get('thread_count', 0)} threads, "
                    f"{result.get('initials_downloaded', 0)} initials, "
                    f"{result.get('attachments_downloaded', 0)} attachments"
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
    print(f"Projects processed: {', '.join(projects_to_run)}")
    print(f"Total threads: {total_threads}")
    print(f"Total thread_info.json uploaded: {total_thread_info}")
    print(f"Total initial.xlsx downloaded: {total_initials}")
    print(f"Total attachments downloaded: {total_attachments}")
    if errors:
        print(f"Errors: {len(errors)}")
    print(f"\nOutput: gs://{TRACE_BUCKET}/{OUTPUT_BASE_PATH}/")
