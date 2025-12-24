"""
Modal worker for backfilling thread_init_data from existing trace_init_data.

This script reorganizes existing data from trace_init_data/ into thread_init_data/
without re-downloading files from Supabase. It:

1. Queries raw LangSmith parquet to get trace_id → thread_id mapping
2. Copies existing files from trace_init_data/{date}/{trace_id}/
   to thread_init_data/{date}/{thread_id}/
3. Generates thread_info.json by aggregating first_query.json files

Input:
    gs://shortcut-training-data/langsmith-traces/trace_init_data/
    └── {date}/
        └── {trace_id}/
            ├── first_query.json
            ├── initial.xlsx
            ├── checkpoint_*.xlsx
            └── attachments/

Output:
    gs://shortcut-training-data/langsmith-traces/thread_init_data/
    └── {date}/
        └── {thread_id}/
            ├── thread_info.json           (aggregated from all traces in thread)
            ├── initial.xlsx               (copied from first trace)
            └── attachments/               (merged from all traces)
                └── {file_id}.{ext}

Usage:
    # Backfill a single date
    modal run --env longdev data-pipeline/src/workers/thread_based/backfill_from_trace_init.py --date 2025-11-24

    # Backfill date range
    modal run --env longdev data-pipeline/src/workers/thread_based/backfill_from_trace_init.py \\
        --start-date 2025-11-20 --end-date 2025-11-24

    # Dry run (show what would be copied)
    modal run --env longdev data-pipeline/src/workers/thread_based/backfill_from_trace_init.py \\
        --date 2025-11-24 --dry-run
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set

import modal

# Modal app for backfill
app = modal.App("thread-backfill-worker")

# Create image with all required dependencies
backfill_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
    "pyarrow>=14.0.0",
    "requests>=2.31.0",
    "boto3>=1.34.0",
    "botocore>=1.34.0",
)

# GCS bucket
TRACE_BUCKET = "shortcut-training-data"

# Paths
TRACE_INIT_PATH = "langsmith-traces/trace_init_data"
THREAD_INIT_PATH = "langsmith-traces/thread_init_data"

# Input paths for raw traces (to get thread_id mapping)
PROJECTS = {
    "longcut": "langsmith-traces/production/longcut",
    "longcut-web": "langsmith-traces/production/longcut-web",
}

# Combined secret for GCS access
DATA_PIPELINE_SECRET = modal.Secret.from_name(
    "data-pipeline-secret-prod-data",
    required_keys=[
        "GCS_ACCESS_KEY_ID",
        "GCS_SECRET_ACCESS_KEY",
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


def get_s3_client(access_key: str, secret_key: str):
    """Create boto3 S3 client for GCS."""
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url="https://storage.googleapis.com",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
        ),
    )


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


def copy_gcs_object(
    s3_client,
    bucket: str,
    source_key: str,
    dest_key: str,
) -> bool:
    """Copy an object within GCS bucket."""
    try:
        s3_client.copy_object(
            Bucket=bucket,
            CopySource={"Bucket": bucket, "Key": source_key},
            Key=dest_key,
        )
        return True
    except Exception as e:
        print(f"    Error copying {source_key}: {e}")
        return False


def get_content_type(filename: str) -> str:
    """Get MIME content type for a file based on extension."""
    ext = filename.lower().split(".")[-1] if "." in filename else ""
    content_types = {
        "pdf": "application/pdf",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "json": "application/json",
    }
    return content_types.get(ext, "application/octet-stream")


# =============================================================================
# Core Functions
# =============================================================================


def get_trace_to_thread_mapping(
    date_str: str,
    access_key: str,
    secret_key: str,
) -> Dict[str, Dict]:
    """
    Get mapping of trace_id -> thread info from raw LangSmith parquet.

    Returns dict mapping trace_id -> {thread_id, user_id, start_time, first_query_data}
    """
    import duckdb

    con = duckdb.connect(":memory:")
    setup_duckdb_gcs(con, access_key, secret_key)

    trace_map: Dict[str, Dict] = {}

    # Query all hours for the date across both projects
    for project_name, base_path in PROJECTS.items():
        pattern = f"s3://{TRACE_BUCKET}/{base_path}/{date_str}_*/**/*.parquet"

        query = f"""
        SELECT
            trace_id,
            COALESCE(
                json_extract_string(extra, '$.metadata.thread_id'),
                trace_id
            ) AS thread_id,
            json_extract_string(extra, '$.metadata.user_id') AS user_id,
            json_extract(inputs, '$.messages[0]') AS first_message,
            json_extract(inputs, '$.file_uploads') AS file_uploads,
            start_time
        FROM read_parquet('{pattern}', union_by_name=true)
        WHERE is_root = true
        """

        try:
            print(f"  Querying {project_name} with pattern: {pattern}")
            result = con.execute(query).fetchall()
            print(f"  Found {len(result)} traces in {project_name}")

            for row in result:
                (
                    trace_id,
                    thread_id,
                    user_id,
                    first_message_json,
                    file_uploads_json,
                    start_time,
                ) = row

                # Parse first message for query
                first_query = None
                first_message_id = None
                workbook_summary = ""
                range_restrictions = ""

                if first_message_json:
                    try:
                        first_message = json.loads(first_message_json)
                        if isinstance(first_message, dict):
                            additional_kwargs = (
                                first_message.get("additional_kwargs") or {}
                            )
                            if isinstance(additional_kwargs, dict):
                                first_query = additional_kwargs.get("query", "")
                                first_message_id = first_message.get("id", "")
                                workbook_summary = additional_kwargs.get(
                                    "workbook_summary", ""
                                )
                                range_restrictions = additional_kwargs.get(
                                    "range_restrictions", ""
                                )
                    except (json.JSONDecodeError, TypeError):
                        pass

                # Parse file uploads
                attachments = []
                if file_uploads_json:
                    try:
                        file_uploads = json.loads(file_uploads_json)
                        if isinstance(file_uploads, list):
                            for fu in file_uploads:
                                if isinstance(fu, dict) and fu.get("file_id"):
                                    attachments.append(
                                        {
                                            "file_id": fu.get("file_id", ""),
                                            "name": fu.get("name", ""),
                                            "type": fu.get("type", ""),
                                            "mime_type": fu.get("mime_type", ""),
                                        }
                                    )
                    except (json.JSONDecodeError, TypeError):
                        pass

                trace_map[trace_id] = {
                    "thread_id": thread_id,
                    "user_id": user_id or "",
                    "start_time": str(start_time) if start_time else "",
                    "first_query": first_query,
                    "first_message_id": first_message_id,
                    "workbook_summary": workbook_summary,
                    "range_restrictions": range_restrictions,
                    "attachments": attachments,
                }

        except Exception as e:
            if "No files found" not in str(e):
                print(f"Warning: Error querying {project_name} for {date_str}: {e}")

    con.close()
    return trace_map


def list_existing_trace_dirs(
    date_str: str,
    s3_client,
) -> Set[str]:
    """List all trace_id directories in trace_init_data for a date."""
    trace_ids = set()
    prefix = f"{TRACE_INIT_PATH}/{date_str}/"

    try:
        paginator = s3_client.get_paginator("list_objects_v2")
        for page in paginator.paginate(
            Bucket=TRACE_BUCKET, Prefix=prefix, Delimiter="/"
        ):
            for common_prefix in page.get("CommonPrefixes", []):
                # Extract trace_id from path like "langsmith-traces/trace_init_data/2025-11-24/trace-uuid/"
                path = common_prefix["Prefix"]
                parts = path.rstrip("/").split("/")
                if len(parts) >= 4:
                    trace_id = parts[-1]
                    # Skip metadata directories
                    if trace_id not in ["trace_metadata", "metadata"]:
                        trace_ids.add(trace_id)
    except Exception as e:
        print(f"Error listing trace dirs for {date_str}: {e}")

    return trace_ids


def list_files_in_trace_dir(
    date_str: str,
    trace_id: str,
    s3_client,
) -> List[str]:
    """List all files in a trace directory."""
    files = []
    prefix = f"{TRACE_INIT_PATH}/{date_str}/{trace_id}/"

    try:
        paginator = s3_client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=TRACE_BUCKET, Prefix=prefix):
            for obj in page.get("Contents", []):
                # Get relative path within trace dir
                key = obj["Key"]
                relative = key[len(prefix) :]
                if relative:
                    files.append(relative)
    except Exception as e:
        print(f"Error listing files for {trace_id}: {e}")

    return files


def read_first_query_json(
    date_str: str,
    trace_id: str,
    s3_client,
) -> Optional[Dict]:
    """Read first_query.json for a trace."""
    key = f"{TRACE_INIT_PATH}/{date_str}/{trace_id}/first_query.json"

    try:
        response = s3_client.get_object(Bucket=TRACE_BUCKET, Key=key)
        content = response["Body"].read().decode("utf-8")
        return json.loads(content)
    except Exception:
        return None


# =============================================================================
# Main Worker
# =============================================================================


@app.function(
    image=backfill_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=3600,  # 1 hour per date
    memory=8192,
    retries=1,
)
def backfill_date(
    date_str: str,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """
    Backfill thread_init_data for a single date from existing trace_init_data.

    Args:
        date_str: Date to backfill (e.g., '2025-11-24')
        dry_run: If True, just report what would be done

    Returns:
        Dict with processing results
    """
    import traceback

    try:
        access_key = os.environ.get("GCS_ACCESS_KEY_ID")
        secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

        if not access_key or not secret_key:
            return {
                "status": "error",
                "date": date_str,
                "error": "GCS credentials not found",
            }

        print(f"[{date_str}] Starting backfill...")

        s3_client = get_s3_client(access_key, secret_key)

        # Step 1: Get trace_id -> thread_id mapping from raw parquet
        print(f"[{date_str}] Getting trace->thread mapping from raw parquet...")
        trace_map = get_trace_to_thread_mapping(date_str, access_key, secret_key)
        print(f"[{date_str}] Found {len(trace_map)} traces in raw parquet")

        # Step 2: List existing trace directories
        print(f"[{date_str}] Listing existing trace_init_data directories...")
        existing_traces = list_existing_trace_dirs(date_str, s3_client)
        print(f"[{date_str}] Found {len(existing_traces)} existing trace directories")

        # Step 3: Group traces by thread_id
        threads: Dict[str, Dict] = {}
        unmapped_traces = []

        for trace_id in existing_traces:
            if trace_id in trace_map:
                info = trace_map[trace_id]
                thread_id = info["thread_id"]

                if thread_id not in threads:
                    threads[thread_id] = {
                        "thread_id": thread_id,
                        "user_id": info["user_id"],
                        "traces": [],
                    }

                threads[thread_id]["traces"].append(
                    {
                        "trace_id": trace_id,
                        "start_time": info["start_time"],
                        "first_query": info["first_query"],
                        "first_message_id": info["first_message_id"],
                        "workbook_summary": info["workbook_summary"],
                        "range_restrictions": info["range_restrictions"],
                        "attachments": info["attachments"],
                    }
                )
            else:
                unmapped_traces.append(trace_id)

        print(
            f"[{date_str}] Grouped into {len(threads)} threads ({len(unmapped_traces)} traces not in raw parquet)"
        )

        if dry_run:
            # Just report what would be done
            thread_summary = []
            for thread_id, thread in list(threads.items())[:10]:
                thread_summary.append(
                    {
                        "thread_id": thread_id,
                        "trace_count": len(thread["traces"]),
                        "trace_ids": [t["trace_id"] for t in thread["traces"]],
                    }
                )

            return {
                "status": "dry_run",
                "date": date_str,
                "total_traces": len(existing_traces),
                "mapped_traces": len(existing_traces) - len(unmapped_traces),
                "unmapped_traces": len(unmapped_traces),
                "thread_count": len(threads),
                "sample_threads": thread_summary,
            }

        # Step 4: Process each thread
        threads_created = 0
        files_copied = 0
        thread_infos_created = 0
        errors = []

        for thread_id, thread in threads.items():
            # Sort traces by time
            traces = sorted(thread["traces"], key=lambda t: t["start_time"] or "")
            trace_ids = [t["trace_id"] for t in traces]

            # Find the first trace with a valid first_query
            first_query_trace = None
            for t in traces:
                if t["first_query"]:
                    first_query_trace = t
                    break

            if not first_query_trace:
                # Skip threads without any first query
                continue

            # Collect all attachments
            all_attachments = []
            for t in traces:
                for att in t.get("attachments", []):
                    att["trace_id"] = t["trace_id"]
                    all_attachments.append(att)

            # Copy initial.xlsx from first trace (if exists)
            # Do this BEFORE building thread_info so has_initial_file is accurate
            first_trace_id = first_query_trace["trace_id"]
            source_initial = (
                f"{TRACE_INIT_PATH}/{date_str}/{first_trace_id}/initial.xlsx"
            )
            dest_initial = f"{THREAD_INIT_PATH}/{date_str}/{thread_id}/initial.xlsx"

            has_initial_file = False
            try:
                if copy_gcs_object(
                    s3_client, TRACE_BUCKET, source_initial, dest_initial
                ):
                    files_copied += 1
                    has_initial_file = True
            except Exception:
                pass  # initial.xlsx may not exist

            # Build thread_info.json with correct has_initial_file value
            thread_info = {
                "thread_id": thread_id,
                "user_id": thread["user_id"],
                "first_query": first_query_trace["first_query"],
                "first_trace_id": first_query_trace["trace_id"],
                "first_message_id": first_query_trace.get("first_message_id", ""),
                "workbook_summary": first_query_trace.get("workbook_summary", ""),
                "range_restrictions": first_query_trace.get("range_restrictions", ""),
                "trace_count": len(traces),
                "trace_ids": trace_ids,
                "first_trace_time": traces[0]["start_time"] if traces else "",
                "last_trace_time": traces[-1]["start_time"] if traces else "",
                "has_initial_file": has_initial_file,
                "attachment_count": len(all_attachments),
                "attachments": all_attachments,
            }

            # Upload thread_info.json
            try:
                json_content = json.dumps(thread_info, indent=2, ensure_ascii=False)
                output_path = (
                    f"{THREAD_INIT_PATH}/{date_str}/{thread_id}/thread_info.json"
                )
                upload_to_gcs(
                    data=json_content.encode("utf-8"),
                    bucket_name=TRACE_BUCKET,
                    blob_path=output_path,
                    access_key=access_key,
                    secret_key=secret_key,
                    content_type="application/json",
                )
                thread_infos_created += 1
            except Exception as e:
                errors.append(
                    {
                        "thread_id": thread_id,
                        "file": "thread_info.json",
                        "error": str(e),
                    }
                )

            # Copy all attachments from all traces in thread
            for trace in traces:
                trace_id = trace["trace_id"]
                trace_files = list_files_in_trace_dir(date_str, trace_id, s3_client)

                for file_path in trace_files:
                    if file_path.startswith("attachments/"):
                        # Copy attachment to thread-level attachments/
                        filename = file_path.split("/")[-1]
                        source_key = (
                            f"{TRACE_INIT_PATH}/{date_str}/{trace_id}/{file_path}"
                        )
                        dest_key = f"{THREAD_INIT_PATH}/{date_str}/{thread_id}/attachments/{filename}"

                        try:
                            if copy_gcs_object(
                                s3_client, TRACE_BUCKET, source_key, dest_key
                            ):
                                files_copied += 1
                        except Exception as e:
                            errors.append(
                                {
                                    "thread_id": thread_id,
                                    "file": file_path,
                                    "error": str(e),
                                }
                            )

            threads_created += 1

        print(
            f"[{date_str}] Created {threads_created} threads, {thread_infos_created} thread_info.json, copied {files_copied} files"
        )

        return {
            "status": "success",
            "date": date_str,
            "total_traces": len(existing_traces),
            "mapped_traces": len(existing_traces) - len(unmapped_traces),
            "thread_count": len(threads),
            "threads_created": threads_created,
            "thread_infos_created": thread_infos_created,
            "files_copied": files_copied,
            "errors": errors if errors else None,
        }

    except Exception as e:
        error_trace = traceback.format_exc()
        print(f"[{date_str}] Fatal error: {e}")
        print(error_trace)
        return {
            "status": "error",
            "date": date_str,
            "error": str(e),
            "traceback": error_trace,
        }


@app.local_entrypoint()
def main(
    date: str = None,
    start_date: str = None,
    end_date: str = None,
    dry_run: bool = False,
):
    """
    Backfill thread_init_data from existing trace_init_data.

    Usage:
        # Single date
        modal run --env longdev data-pipeline/src/workers/thread_based/backfill_from_trace_init.py --date 2025-11-24

        # Date range
        modal run --env longdev data-pipeline/src/workers/thread_based/backfill_from_trace_init.py \\
            --start-date 2025-11-20 --end-date 2025-11-24

        # Dry run
        modal run --env longdev data-pipeline/src/workers/thread_based/backfill_from_trace_init.py \\
            --date 2025-11-24 --dry-run
    """
    if date:
        dates = [date]
    elif start_date and end_date:
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(end_date, "%Y-%m-%d")
        dates = []
        current = start_dt
        while current <= end_dt:
            dates.append(current.strftime("%Y-%m-%d"))
            current += timedelta(days=1)
    else:
        print("Error: Must provide --date or --start-date and --end-date")
        return

    print("=" * 80)
    print("BACKFILL THREAD_INIT_DATA FROM TRACE_INIT_DATA")
    print("=" * 80)
    print(f"Dates to process: {len(dates)}")
    print(f"Dry run: {dry_run}")
    print()
    print(f"Source: gs://{TRACE_BUCKET}/{TRACE_INIT_PATH}/")
    print(f"Destination: gs://{TRACE_BUCKET}/{THREAD_INIT_PATH}/")
    print()

    if dry_run:
        print("[DRY RUN] Will show what would be done without making changes")
        print()

    total_threads = 0
    total_files = 0
    errors = []

    for result in backfill_date.map(dates, [dry_run] * len(dates)):
        if result["status"] == "success":
            total_threads += result.get("threads_created", 0)
            total_files += result.get("files_copied", 0)
            print(
                f"  [SUCCESS] {result['date']}: "
                f"{result.get('threads_created', 0)} threads, "
                f"{result.get('files_copied', 0)} files"
            )
            if result.get("errors"):
                errors.extend(result["errors"])
        elif result["status"] == "dry_run":
            print(
                f"  [DRY RUN] {result['date']}: "
                f"{result.get('thread_count', 0)} threads from {result.get('mapped_traces', 0)} traces"
            )
            if result.get("sample_threads"):
                for t in result["sample_threads"][:3]:
                    print(
                        f"    - Thread {t['thread_id'][:8]}...: {t['trace_count']} traces"
                    )
        else:
            errors.append(result)
            print(f"  [ERROR] {result['date']}: {result.get('error', 'Unknown error')}")

    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)
    if not dry_run:
        print(f"Total threads created: {total_threads}")
        print(f"Total files copied: {total_files}")
    if errors:
        print(f"Errors: {len(errors)}")
    print(f"\nOutput: gs://{TRACE_BUCKET}/{THREAD_INIT_PATH}/")
