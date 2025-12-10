"""
Modal worker for generating trace init data metadata.

Scans the trace_init_data directory and creates a metadata parquet file
that summarizes what data exists for each trace.

Output structure:
    gs://shortcut-training-data/langsmith-traces/trace_init_data/metadata/
    └── {date}.parquet

Each row contains:
    - trace_id: str
    - user_id: str
    - has_first_query: bool
    - has_initial_checkpoint: bool
    - has_attachments: bool
    - attachment_count: int
    - first_query_path: str (if exists)
    - checkpoint_path: str (if exists)
    - attachment_paths: list[str] (if any)
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List

import modal

if TYPE_CHECKING:
    pass

# Modal app for metadata generation
app = modal.App("trace-init-metadata-worker")

# Create image with all required dependencies
metadata_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
    "pyarrow>=14.0.0",
)

# GCS bucket
TRACE_BUCKET = "shortcut-training-data"

# Base path for trace init data
TRACE_INIT_BASE_PATH = "langsmith-traces/trace_init_data"

# Output path for metadata
METADATA_OUTPUT_PATH = "langsmith-traces/trace_init_data/metadata"

# Combined secret for GCS access
DATA_PIPELINE_SECRET = modal.Secret.from_name(
    "data-pipeline-secret-prod-data",
    required_keys=[
        "GCS_ACCESS_KEY_ID",
        "GCS_SECRET_ACCESS_KEY",
    ],
)


@app.function(
    image=metadata_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=1800,  # 30 min per day
    memory=4096,
    retries=2,
)
def generate_metadata_for_date(
    date_str: str,
) -> Dict[str, Any]:
    """
    Generate metadata parquet for a single date.

    Scans gs://shortcut-training-data/langsmith-traces/trace_init_data/{date}/
    and creates a metadata file at:
    gs://shortcut-training-data/langsmith-traces/trace_init_data/metadata/{date}.parquet

    Args:
        date_str: Date string (e.g., '2025-11-24')

    Returns:
        Dict with processing results
    """
    import duckdb
    import pandas as pd
    import tempfile

    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "date": date_str,
            "error": "GCS credentials not found",
        }

    print(f"[{date_str}] Starting metadata generation")

    try:
        con = duckdb.connect(":memory:")
        con.execute(f"""
            SET s3_endpoint='storage.googleapis.com';
            SET s3_access_key_id='{access_key}';
            SET s3_secret_access_key='{secret_key}';
            SET s3_url_style='path';
            SET s3_use_ssl=true;
        """)

        # List all files in the date directory
        date_path = f"s3://{TRACE_BUCKET}/{TRACE_INIT_BASE_PATH}/{date_str}"

        # Use glob to find all files
        try:
            files_result = con.execute(f"""
                SELECT file FROM glob('{date_path}/**/*')
            """).fetchall()
        except Exception as e:
            if "No files found" in str(e) or "does not exist" in str(e).lower():
                print(f"[{date_str}] No files found for this date")
                con.close()
                return {
                    "status": "success",
                    "date": date_str,
                    "trace_count": 0,
                    "output_path": None,
                }
            raise

        if not files_result:
            print(f"[{date_str}] No files found for this date")
            con.close()
            return {
                "status": "success",
                "date": date_str,
                "trace_count": 0,
                "output_path": None,
            }

        # Parse file paths to extract trace info
        # Path format: s3://bucket/path/date/trace_id/filename
        trace_data: Dict[str, Dict] = {}

        for (file_path,) in files_result:
            # Extract trace_id and filename from path
            # Example: s3://bucket/.../2025-11-24/trace-id-xxx/first_query.json
            parts = file_path.split("/")

            # Find the date index and get trace_id (next part)
            try:
                date_idx = parts.index(date_str)
                trace_id = parts[date_idx + 1]
                remaining = "/".join(parts[date_idx + 2 :])
            except (ValueError, IndexError):
                continue

            if trace_id not in trace_data:
                trace_data[trace_id] = {
                    "trace_id": trace_id,
                    "user_id": "",
                    "has_first_query": False,
                    "has_initial_checkpoint": False,
                    "has_attachments": False,
                    "attachment_count": 0,
                    "first_query_path": "",
                    "checkpoint_path": "",
                    "attachment_paths": [],
                }

            # Check file type
            if remaining == "first_query.json":
                trace_data[trace_id]["has_first_query"] = True
                trace_data[trace_id]["first_query_path"] = file_path

                # Try to read user_id from first_query.json
                try:
                    query_content = con.execute(f"""
                        SELECT content FROM read_text('{file_path}')
                    """).fetchone()
                    if query_content:
                        query_json = json.loads(query_content[0])
                        trace_data[trace_id]["user_id"] = query_json.get("user_id", "")
                except Exception:
                    pass

            elif remaining == "initial.xlsx" or remaining.startswith("checkpoint_"):
                trace_data[trace_id]["has_initial_checkpoint"] = True
                if remaining == "initial.xlsx":
                    trace_data[trace_id]["checkpoint_path"] = file_path

            elif remaining.startswith("attachments/"):
                trace_data[trace_id]["has_attachments"] = True
                trace_data[trace_id]["attachment_count"] += 1
                trace_data[trace_id]["attachment_paths"].append(file_path)

        print(f"[{date_str}] Found {len(trace_data)} traces")

        if len(trace_data) == 0:
            return {
                "status": "success",
                "date": date_str,
                "trace_count": 0,
                "output_path": None,
            }

        # Convert to DataFrame
        rows = list(trace_data.values())

        # Convert attachment_paths list to JSON string for parquet
        for row in rows:
            row["attachment_paths"] = json.dumps(row["attachment_paths"])

        df = pd.DataFrame(rows)

        # Ensure column order
        columns = [
            "trace_id",
            "user_id",
            "has_first_query",
            "has_initial_checkpoint",
            "has_attachments",
            "attachment_count",
            "first_query_path",
            "checkpoint_path",
            "attachment_paths",
        ]
        df = df[columns]

        # Write to temp file
        with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as tmp:
            tmp_path = tmp.name
        df.to_parquet(tmp_path, compression="snappy", index=False)

        # Upload to GCS
        output_path = f"{METADATA_OUTPUT_PATH}/{date_str}.parquet"
        gcs_path = f"s3://{TRACE_BUCKET}/{output_path}"

        con.execute(f"""
            COPY (SELECT * FROM read_parquet('{tmp_path}'))
            TO '{gcs_path}'
            (FORMAT PARQUET, COMPRESSION 'snappy')
        """)

        # Clean up
        os.unlink(tmp_path)
        con.close()

        print(f"[{date_str}] Written metadata to {gcs_path}")

        return {
            "status": "success",
            "date": date_str,
            "trace_count": len(trace_data),
            "has_first_query_count": sum(
                1 for t in trace_data.values() if t["has_first_query"]
            ),
            "has_checkpoint_count": sum(
                1 for t in trace_data.values() if t["has_initial_checkpoint"]
            ),
            "has_attachments_count": sum(
                1 for t in trace_data.values() if t["has_attachments"]
            ),
            "output_path": f"gs://{TRACE_BUCKET}/{output_path}",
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
    dry_run: bool = False,
):
    """
    Generate metadata parquet files for trace init data.

    Usage:
        # Single date
        modal run --env longdev data-pipeline/workers/modal/trace_init_metadata_worker.py --date 2025-11-24

        # Date range
        modal run --env longdev data-pipeline/workers/modal/trace_init_metadata_worker.py --start-date 2025-11-20 --end-date 2025-11-24

        # Dry run
        modal run --env longdev data-pipeline/workers/modal/trace_init_metadata_worker.py --date 2025-11-24 --dry-run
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
    print("GENERATE TRACE INIT DATA METADATA")
    print("=" * 80)
    print(f"Date range: {start_dt.date()} to {end_dt.date()}")
    print()
    print(f"Input: gs://{TRACE_BUCKET}/{TRACE_INIT_BASE_PATH}/{{date}}/")
    print(f"Output: gs://{TRACE_BUCKET}/{METADATA_OUTPUT_PATH}/{{date}}.parquet")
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
    total_first_query = 0
    total_checkpoint = 0
    total_attachments = 0
    errors = []

    for result in generate_metadata_for_date.map(all_dates):
        if result["status"] == "success":
            total_traces += result.get("trace_count", 0)
            total_first_query += result.get("has_first_query_count", 0)
            total_checkpoint += result.get("has_checkpoint_count", 0)
            total_attachments += result.get("has_attachments_count", 0)

            if result.get("trace_count", 0) > 0:
                print(
                    f"  [SUCCESS] {result['date']}: "
                    f"{result['trace_count']} traces "
                    f"(query: {result.get('has_first_query_count', 0)}, "
                    f"checkpoint: {result.get('has_checkpoint_count', 0)}, "
                    f"attachments: {result.get('has_attachments_count', 0)})"
                )
        else:
            errors.append(result)
            print(f"  [ERROR] {result['date']}: {result.get('error', 'Unknown error')}")

    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)
    print(f"Total traces: {total_traces}")
    print(f"  - with first_query: {total_first_query}")
    print(f"  - with checkpoint: {total_checkpoint}")
    print(f"  - with attachments: {total_attachments}")
    if errors:
        print(f"Errors: {len(errors)}")
    print(f"\nOutput: gs://{TRACE_BUCKET}/{METADATA_OUTPUT_PATH}/")
