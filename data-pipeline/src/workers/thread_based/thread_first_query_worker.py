"""
Modal worker for extracting first user query from traces, organized by thread_id.

Each worker processes a single hour of trace data from GCS, extracts
the first user query from root traces, and uploads to GCS organized by thread.

The first query is found at: inputs.messages[0].additional_kwargs.query

Output structure:
    gs://shortcut-training-data/langsmith-traces/thread_init_data/
    └── {date}/
        └── {thread_id}/
            └── traces/
                └── {trace_id}/
                    └── first_query.json

Usage:
    # Single date, all hours
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_first_query_worker.py --date 2025-11-24

    # Date range
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_first_query_worker.py \\
        --start-date 2025-11-20 --end-date 2025-11-24

    # Dry run
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_first_query_worker.py \\
        --date 2025-11-24 --dry-run
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import modal

# Modal app for first query extraction
app = modal.App("thread-first-query-worker")

# Create image with all required dependencies
query_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
    "pyarrow>=14.0.0",
    "requests>=2.31.0",
)

# GCS bucket
TRACE_BUCKET = "shortcut-training-data"

# Input paths for traces
PROJECTS = {
    "longcut": "langsmith-traces/production/longcut",
    "longcut-web": "langsmith-traces/production/longcut-web",
}

# Output path (thread-based structure)
OUTPUT_BASE_PATH = "langsmith-traces/thread_init_data"

# Combined secret for GCS access
DATA_PIPELINE_SECRET = modal.Secret.from_name(
    "data-pipeline-secret-prod-data",
    required_keys=[
        "GCS_ACCESS_KEY_ID",
        "GCS_SECRET_ACCESS_KEY",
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


# =============================================================================
# Core Worker Functions
# =============================================================================


def extract_first_queries_for_hour(
    project_name: str,
    hour_path: str,
    access_key: str,
    secret_key: str,
) -> List[Dict]:
    """Extract first user query for each trace in a single hour from GCS."""
    import duckdb

    base_path = PROJECTS[project_name]
    partition_path = f"gs://{TRACE_BUCKET}/{base_path}/{hour_path}/**/*.parquet"

    con = duckdb.connect(":memory:")
    setup_duckdb_gcs(con, access_key, secret_key)

    # Query root traces and extract first message + thread_id
    query = f"""
    SELECT
        id,
        trace_id,
        json_extract_string(extra, '$.metadata.thread_id') AS thread_id,
        json_extract_string(extra, '$.metadata.user_id') AS user_id,
        json_extract(inputs, '$.messages[0]') AS first_message,
        start_time,
        name
    FROM read_parquet('{partition_path}', union_by_name=true)
    WHERE is_root = true
    """

    try:
        result = con.execute(query).fetchall()
        con.close()

        queries = []
        for row in result:
            (
                run_id,
                trace_id,
                thread_id,
                user_id,
                first_message_json,
                start_time,
                name,
            ) = row

            # Use trace_id as fallback if no thread_id
            if not thread_id:
                thread_id = trace_id

            # Skip if no first message
            if not first_message_json:
                continue

            try:
                first_message = json.loads(first_message_json)
            except (json.JSONDecodeError, TypeError):
                continue

            if not isinstance(first_message, dict):
                continue

            additional_kwargs = first_message.get("additional_kwargs") or {}
            if not isinstance(additional_kwargs, dict):
                continue

            user_query = additional_kwargs.get("query", "")
            if not user_query:
                continue

            # Extract other useful fields
            message_id = first_message.get("id", "")
            message_type = first_message.get("type", "")
            content = first_message.get("content", "")
            workbook_summary = additional_kwargs.get("workbook_summary", "")
            range_restrictions = additional_kwargs.get("range_restrictions", "")
            file_uploads = additional_kwargs.get("file_uploads") or []

            query_data = {
                "run_id": run_id,
                "trace_id": trace_id,
                "thread_id": thread_id,
                "user_id": user_id or "",
                "message_id": message_id,
                "message_type": message_type,
                "query": user_query,
                "content": content,
                "workbook_summary": workbook_summary,
                "range_restrictions": range_restrictions,
                "file_uploads": file_uploads,
                "start_time": str(start_time) if start_time else "",
                "run_name": name or "",
            }
            queries.append(query_data)

        return queries

    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return []
        raise


@app.function(
    image=query_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=1800,  # 30 min per hour
    memory=4096,
    retries=2,
)
def process_hour_partition_first_query(
    project_name: str,
    hour_path: str,
) -> Dict[str, Any]:
    """
    Process a single hour of traces and extract first user query.

    Writes output to GCS at:
    gs://shortcut-training-data/langsmith-traces/thread_init_data/{date}/{thread_id}/traces/{trace_id}/first_query.json

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        hour_path: Hour directory name (e.g., '2025-11-10_11-12')

    Returns:
        Dict with processing results
    """
    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": "GCS credentials not found",
        }

    date_str, _ = parse_hour_path(hour_path)

    print(f"[{hour_path}] Starting first query extraction for {project_name}")

    try:
        queries = extract_first_queries_for_hour(
            project_name=project_name,
            hour_path=hour_path,
            access_key=access_key,
            secret_key=secret_key,
        )

        print(f"[{hour_path}] Extracted {len(queries)} first queries")

        if len(queries) == 0:
            return {
                "status": "success",
                "hour_path": hour_path,
                "trace_count": 0,
                "queries_uploaded": 0,
                "thread_count": 0,
            }

        # Upload each query to GCS (organized by thread_id)
        queries_uploaded = 0
        threads_seen = set()
        errors = []

        for query_data in queries:
            trace_id = query_data["trace_id"]
            thread_id = query_data["thread_id"]
            threads_seen.add(thread_id)

            try:
                json_content = json.dumps(query_data, indent=2, ensure_ascii=False)

                # Thread-based output path
                output_path = f"{OUTPUT_BASE_PATH}/{date_str}/{thread_id}/traces/{trace_id}/first_query.json"
                upload_to_gcs(
                    data=json_content.encode("utf-8"),
                    bucket_name=TRACE_BUCKET,
                    blob_path=output_path,
                    access_key=access_key,
                    secret_key=secret_key,
                    content_type="application/json",
                )
                queries_uploaded += 1

            except Exception as e:
                errors.append(
                    {
                        "trace_id": trace_id,
                        "thread_id": thread_id,
                        "error": str(e),
                    }
                )

        print(
            f"[{hour_path}] Uploaded {queries_uploaded} first queries to {len(threads_seen)} threads"
        )

        return {
            "status": "success",
            "hour_path": hour_path,
            "trace_count": len(queries),
            "queries_uploaded": queries_uploaded,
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
    Extract first user query from traces, organized by thread_id.

    Usage:
        # Single date, all hours
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_first_query_worker.py --date 2025-11-24

        # Date range
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_first_query_worker.py \\
            --start-date 2025-11-20 --end-date 2025-11-24

        # Dry run
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_first_query_worker.py \\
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
    print("EXTRACT FIRST USER QUERY (THREAD-BASED)")
    print("=" * 80)
    print(f"Project: {project}")
    print(f"Date range: {start_dt.date()} to {end_dt.date()}")
    print(f"Hours: {start_hour:02d}:00 to {end_hour:02d}:59")
    print()
    print(
        f"Output: gs://{TRACE_BUCKET}/{OUTPUT_BASE_PATH}/{{date}}/{{thread_id}}/traces/{{trace_id}}/first_query.json"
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
    total_uploaded = 0
    total_threads = 0
    errors = []

    for result in process_hour_partition_first_query.map(
        [project] * len(all_hours),
        all_hours,
    ):
        if result["status"] == "success":
            total_traces += result.get("trace_count", 0)
            total_uploaded += result.get("queries_uploaded", 0)
            total_threads += result.get("thread_count", 0)
            if result.get("queries_uploaded", 0) > 0:
                print(
                    f"  [SUCCESS] {result['hour_path']}: "
                    f"{result.get('queries_uploaded', 0)} queries, "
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
    print(f"Total traces processed: {total_traces}")
    print(f"Total queries uploaded: {total_uploaded}")
    print(f"Total threads: {total_threads}")
    if errors:
        print(f"Errors: {len(errors)}")
    print(f"\nOutput: gs://{TRACE_BUCKET}/{OUTPUT_BASE_PATH}/")
