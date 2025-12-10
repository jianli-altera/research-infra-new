"""
Modal worker for fetching file attachments from traces.

Each worker processes a single hour of trace data from GCS, extracts
file_uploads from root traces, and checks Supabase for matching files
in the longcut.blobs bucket.

File naming convention in longcut.blobs:
- PDF files: file_id + ".txt" (converted to text)
- Other files (png, jpg, etc.): file_id + original extension
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List

import modal

if TYPE_CHECKING:
    import pandas as pd

# Modal app for attachment fetching
app = modal.App("fetch-attachment-worker")

# Create image with all required dependencies
attachment_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
    "pyarrow>=14.0.0",
    "supabase>=2.0.0",
)

# GCS bucket for traces
TRACE_BUCKET = "shortcut-training-data"
PROJECTS = {
    "longcut": "langsmith-traces/production/longcut",
    "longcut-web": "langsmith-traces/production/longcut-web",
}

# Output path for attachment metadata
OUTPUT_BASE_PATH = "langsmith-traces/trace_conversion/attachments"

# Supabase bucket for file attachments
ATTACHMENT_BUCKET = "longcut.blobs"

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


def get_blob_filename(original_name: str, file_id: str) -> str:
    """
    Determine the blob filename in Supabase storage.

    In Supabase longcut.blobs, files are stored using just the file_id
    without any extension.

    Args:
        original_name: Original filename (e.g., "document.pdf", "image.png")
        file_id: UUID file identifier

    Returns:
        Blob filename to look for in storage (just the file_id)
    """
    # Files are stored in Supabase without extension, just the file_id
    return file_id


@app.function(
    image=attachment_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=1800,  # 30 min per hour-partition
    memory=4096,  # 4GB for DuckDB
    retries=2,
)
def process_hour_partition_attachments(
    project_name: str,
    hour_path: str,
    skip_blob_lookup: bool = False,
) -> Dict[str, Any]:
    """
    Process a single hour of traces and extract file attachment data.

    Writes output to GCS at:
    gs://shortcut-training-data/langsmith-traces/trace_conversion/attachments/{project}/{date}/{hour}.parquet

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        hour_path: Hour directory name (e.g., '2025-11-10_11-12')
        skip_blob_lookup: If True, skip Supabase blob existence check

    Returns:
        Dict with processing results including:
        - status: "success" or "error"
        - hour_path: The processed hour
        - trace_count: Number of traces with file_uploads
        - attachment_count: Total number of attachments extracted
        - output_path: GCS path where parquet was written
        - blob_found_count: Number of attachments found in blob storage
        - error: Error message if failed
    """
    # Get GCS credentials
    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": "GCS credentials not found",
        }

    print(f"[{hour_path}] Starting attachment extraction for {project_name}")

    try:
        # Extract attachments from this hour
        attachments = extract_attachments_for_hour(
            project_name=project_name,
            hour_path=hour_path,
            access_key=access_key,
            secret_key=secret_key,
        )

        # Count unique traces
        trace_ids = set(a["trace_id"] for a in attachments)
        print(
            f"[{hour_path}] Extracted {len(attachments)} attachments from {len(trace_ids)} traces"
        )

        if len(attachments) == 0:
            return {
                "status": "success",
                "hour_path": hour_path,
                "trace_count": 0,
                "attachment_count": 0,
                "output_path": None,
                "blob_found_count": 0,
            }

        # Optionally check blob existence
        blob_found_count = 0
        if not skip_blob_lookup:
            attachments, blob_found_count = check_blob_existence(attachments)
            print(f"[{hour_path}] Found {blob_found_count} blobs in storage")

        # Write to GCS
        output_path = write_attachments_to_gcs(
            attachments=attachments,
            project_name=project_name,
            hour_path=hour_path,
            access_key=access_key,
            secret_key=secret_key,
            include_blob_info=not skip_blob_lookup,
        )
        print(f"[{hour_path}] Written to {output_path}")

        return {
            "status": "success",
            "hour_path": hour_path,
            "trace_count": len(trace_ids),
            "attachment_count": len(attachments),
            "output_path": output_path,
            "blob_found_count": blob_found_count,
        }

    except Exception as e:
        import traceback

        error_trace = traceback.format_exc()
        print(f"[{hour_path}] Error: {e}")
        print(f"[{hour_path}] Full traceback:\n{error_trace}")
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": str(e),
            "traceback": error_trace,
        }


def extract_attachments_for_hour(
    project_name: str,
    hour_path: str,
    access_key: str,
    secret_key: str,
) -> List[Dict]:
    """Extract file attachment data for a single hour from GCS."""
    import duckdb

    base_path = PROJECTS[project_name]
    partition_path = f"gs://{TRACE_BUCKET}/{base_path}/{hour_path}/**/*.parquet"

    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)

    # Query root traces with file_uploads
    query = f"""
    WITH filtered AS (
        SELECT
            id,
            trace_id,
            extra,
            inputs,
            start_time,
            name
        FROM read_parquet('{partition_path}', union_by_name=true)
        WHERE is_root = true
    )
    SELECT
        id,
        trace_id,
        json_extract_string(extra, '$.metadata.user_id') AS user_id,
        json_extract(inputs, '$.file_uploads') AS file_uploads,
        start_time,
        name
    FROM filtered
    WHERE json_array_length(json_extract(inputs, '$.file_uploads')) > 0
    """

    try:
        result = con.execute(query).fetchall()
        con.close()

        attachments = []
        for row in result:
            run_id, trace_id, user_id, file_uploads_json, start_time, name = row

            # Parse file_uploads
            if file_uploads_json:
                file_uploads = json.loads(file_uploads_json)
            else:
                continue

            for file_upload in file_uploads:
                # Skip if file_upload is None or not a dict
                if not file_upload or not isinstance(file_upload, dict):
                    continue

                original_name = file_upload.get("name", "")
                file_id = file_upload.get("file_id", "")
                file_type = file_upload.get("type", "")
                mime_type = file_upload.get("mime_type", "")
                status = file_upload.get("status", "")

                if not file_id:
                    continue

                # Determine blob filename
                blob_filename = get_blob_filename(original_name, file_id)

                attachment = {
                    "run_id": run_id,
                    "trace_id": trace_id,
                    "user_id": user_id or "",
                    "file_id": file_id,
                    "original_name": original_name,
                    "blob_filename": blob_filename,
                    "file_type": file_type,
                    "mime_type": mime_type,
                    "upload_status": status,
                    "start_time": str(start_time) if start_time else "",
                    "run_name": name or "",
                }
                attachments.append(attachment)

        return attachments

    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return []
        raise


def check_blob_existence(
    attachments: List[Dict],
) -> tuple[List[Dict], int]:
    """
    Check if blobs exist in Supabase storage.

    Returns:
        Tuple of (updated attachments, count of blobs found)
    """
    from supabase import create_client

    url = os.environ.get("SUPABASE_PROJECT_URL")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")

    if not url or not key:
        # Skip blob lookup if credentials not available
        for attachment in attachments:
            attachment["blob_exists"] = False
            attachment["blob_path"] = ""
            attachment["blob_size"] = 0
            attachment["blob_created_at"] = ""
        return attachments, 0

    supabase = create_client(url, key)

    # Group attachments by user_id for efficient lookup
    user_attachments: Dict[str, List[Dict]] = {}
    for attachment in attachments:
        user_id = attachment.get("user_id", "")
        if user_id:
            if user_id not in user_attachments:
                user_attachments[user_id] = []
            user_attachments[user_id].append(attachment)

    # Fetch file listings for each user
    user_files: Dict[str, Dict[str, Dict]] = {}
    for user_id in user_attachments.keys():
        try:
            response = supabase.storage.from_(ATTACHMENT_BUCKET).list(
                user_id, {"limit": 1000}
            )
            if response:
                files = {}
                for file in response:
                    # Skip if file is None or not a dict
                    if not file or not isinstance(file, dict):
                        continue
                    name = file.get("name", "")
                    if not name:
                        continue
                    metadata = file.get("metadata") or {}
                    files[name] = {
                        "path": f"{user_id}/{name}",
                        "size": metadata.get("size", 0)
                        if isinstance(metadata, dict)
                        else 0,
                        "created_at": file.get("created_at", ""),
                    }
                user_files[user_id] = files
        except Exception:
            user_files[user_id] = {}

    # Match attachments to blobs
    blob_found_count = 0
    for attachment in attachments:
        user_id = attachment.get("user_id", "")
        blob_filename = attachment.get("blob_filename", "")

        if user_id and blob_filename:
            files = user_files.get(user_id, {})
            blob_info = files.get(blob_filename)

            if blob_info:
                blob_found_count += 1
                attachment["blob_exists"] = True
                attachment["blob_path"] = blob_info["path"]
                attachment["blob_size"] = blob_info.get("size", 0)
                attachment["blob_created_at"] = blob_info.get("created_at", "")
            else:
                attachment["blob_exists"] = False
                attachment["blob_path"] = ""
                attachment["blob_size"] = 0
                attachment["blob_created_at"] = ""
        else:
            attachment["blob_exists"] = False
            attachment["blob_path"] = ""
            attachment["blob_size"] = 0
            attachment["blob_created_at"] = ""

    return attachments, blob_found_count


def write_attachments_to_gcs(
    attachments: List[Dict],
    project_name: str,
    hour_path: str,
    access_key: str,
    secret_key: str,
    include_blob_info: bool = True,
) -> str:
    """
    Write attachments to GCS as a Parquet file.

    Output path: gs://{TRACE_BUCKET}/{OUTPUT_BASE_PATH}/{project}/{date}/{hour}.parquet
    """
    import tempfile

    import duckdb
    import pandas as pd

    # Parse date from hour_path (e.g., "2025-11-10_11-12" -> "2025-11-10", "11-12")
    date_part = hour_path.split("_")[0]
    hour_part = hour_path.replace(date_part + "_", "")

    # Build output path
    output_path = f"{OUTPUT_BASE_PATH}/{project_name}/{date_part}/{hour_part}.parquet"

    # Define columns
    base_columns = [
        "run_id",
        "trace_id",
        "user_id",
        "file_id",
        "original_name",
        "blob_filename",
        "file_type",
        "mime_type",
        "upload_status",
        "start_time",
        "run_name",
    ]
    blob_columns = ["blob_exists", "blob_path", "blob_size", "blob_created_at"]

    if include_blob_info:
        columns = base_columns + blob_columns
    else:
        columns = base_columns

    # Create DataFrame
    df = pd.DataFrame(attachments)
    # Ensure all columns exist
    for col in columns:
        if col not in df.columns:
            if col == "blob_exists":
                df[col] = False
            elif col == "blob_size":
                df[col] = 0
            else:
                df[col] = ""
    df = df[columns]

    # Write to temp parquet file
    with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as tmp:
        tmp_path = tmp.name
    df.to_parquet(tmp_path, compression="snappy", index=False)

    # Upload to GCS using DuckDB
    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)

    gcs_path = f"s3://{TRACE_BUCKET}/{output_path}"
    con.execute(f"""
        COPY (SELECT * FROM read_parquet('{tmp_path}'))
        TO '{gcs_path}'
        (FORMAT PARQUET, COMPRESSION 'snappy')
    """)
    con.close()

    # Clean up temp file
    os.unlink(tmp_path)

    return f"gs://{TRACE_BUCKET}/{output_path}"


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
    skip_blob_lookup: bool = False,
    dry_run: bool = False,
):
    """
    Extract file attachments from traces and check blob existence.

    Usage:
        # Single date, all hours
        modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --date 2025-11-24

        # Single date, specific hours
        modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --date 2025-11-24 --start-hour 14 --end-hour 14

        # Date range
        modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --start-date 2025-11-20 --end-date 2025-11-24

        # Skip blob lookup (just extract metadata)
        modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --date 2025-11-24 --skip-blob-lookup

        # Dry run (show what would be processed)
        modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --date 2025-11-24 --dry-run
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
    print("EXTRACT FILE ATTACHMENTS FROM TRACES")
    print("=" * 80)
    print(f"Project: {project}")
    print(f"Date range: {start_dt.date()} to {end_dt.date()}")
    print(f"Hours: {start_hour:02d}:00 to {end_hour:02d}:59")
    print(f"Skip blob lookup: {skip_blob_lookup}")
    print()
    print(
        f"Output: gs://shortcut-training-data/langsmith-traces/trace_conversion/attachments/{project}/"
    )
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

    # Submit workers in parallel
    print(f"\nSubmitting {len(all_hours)} workers...")
    print()

    total_traces = 0
    total_attachments = 0
    total_blobs_found = 0
    output_paths = []
    errors = []

    for result in process_hour_partition_attachments.map(
        [project] * len(all_hours),
        all_hours,
        [skip_blob_lookup] * len(all_hours),
    ):
        if result["status"] == "success":
            total_traces += result.get("trace_count", 0)
            total_attachments += result.get("attachment_count", 0)
            total_blobs_found += result.get("blob_found_count", 0)
            if result.get("output_path"):
                output_paths.append(result["output_path"])
            print(
                f"  [SUCCESS] {result['hour_path']}: "
                f"{result['trace_count']} traces, "
                f"{result['attachment_count']} attachments"
                + (
                    f", {result.get('blob_found_count', 0)} blobs found"
                    if not skip_blob_lookup
                    else ""
                )
            )
        else:
            errors.append(result)
            print(
                f"  [ERROR] {result['hour_path']}: {result.get('error', 'Unknown error')}"
            )
            # Note: Full traceback is printed in the worker logs (Modal container output)

    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)
    print(f"Total traces with attachments: {total_traces}")
    print(f"Total attachments: {total_attachments}")
    if not skip_blob_lookup:
        print(f"Total blobs found: {total_blobs_found}")
    print(f"Output files written: {len(output_paths)}")
    if errors:
        print(f"Failed hours: {len(errors)}")
    print(
        f"\nOutput: gs://shortcut-training-data/langsmith-traces/trace_conversion/attachments/{project}/"
    )
