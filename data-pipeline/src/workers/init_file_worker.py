"""
Modal worker for extracting conversation init file (checkpoint) data.

Each worker processes a single hour of trace data from GCS, extracts
user_id and first_message_id for root traces, and optionally checks
Supabase for matching checkpoint files.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List, Optional

import modal

if TYPE_CHECKING:
    import pandas as pd

# Modal app for init file extraction
app = modal.App("init-file-extractor")

# Create image with all required dependencies
init_file_image = modal.Image.debian_slim(python_version="3.12").pip_install(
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

# Output path for extracted init files
OUTPUT_BASE_PATH = "langsmith-traces/trace_conversion"

# Supabase bucket for checkpoints
CHECKPOINT_BUCKET = "longcut.blobs"

# Combined secret for GCS and Supabase access
# Required environment variables:
#   - GCS_ACCESS_KEY_ID: GCS HMAC access key
#   - GCS_SECRET_ACCESS_KEY: GCS HMAC secret key
#   - SUPABASE_PROJECT_URL: Supabase project URL
#   - SUPABASE_SERVICE_ROLE_KEY: Supabase service role key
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
    image=init_file_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=1800,  # 30 min per hour-partition
    memory=4096,  # 4GB for DuckDB
    retries=2,
)
def process_hour_partition_init_files(
    project_name: str,
    hour_path: str,
    skip_checkpoint_lookup: bool = False,
) -> Dict[str, Any]:
    """
    Process a single hour of traces and extract init file data.

    Writes output to GCS at:
    gs://shortcut-training-data/langsmith-traces/trace_conversion/{project}/{date}/{hour}.parquet

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        hour_path: Hour directory name (e.g., '2025-11-10_11-12')
        skip_checkpoint_lookup: If True, skip Supabase checkpoint lookup

    Returns:
        Dict with processing results including:
        - status: "success" or "error"
        - hour_path: The processed hour
        - trace_count: Number of traces extracted
        - output_path: GCS path where parquet was written
        - checkpoint_count: Number of traces with checkpoints
        - error: Error message if failed
    """
    import duckdb

    # Get GCS credentials from datapipeline-gcp-secret
    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": "GCS credentials not found",
        }

    print(f"[{hour_path}] Starting processing for {project_name}")

    try:
        # Extract traces from this hour
        traces = extract_traces_for_hour(
            project_name=project_name,
            hour_path=hour_path,
            access_key=access_key,
            secret_key=secret_key,
        )

        print(f"[{hour_path}] Extracted {len(traces)} traces")

        if len(traces) == 0:
            return {
                "status": "success",
                "hour_path": hour_path,
                "trace_count": 0,
                "output_path": None,
                "checkpoint_count": 0,
            }

        # Optionally lookup checkpoints
        checkpoint_count = 0
        if not skip_checkpoint_lookup:
            traces, checkpoint_count = lookup_checkpoints_for_traces(traces)
            print(f"[{hour_path}] Found {checkpoint_count} with checkpoints")

        # Write to GCS
        output_path = write_traces_to_gcs(
            traces=traces,
            project_name=project_name,
            hour_path=hour_path,
            access_key=access_key,
            secret_key=secret_key,
            include_checkpoints=not skip_checkpoint_lookup,
        )
        print(f"[{hour_path}] Written to {output_path}")

        return {
            "status": "success",
            "hour_path": hour_path,
            "trace_count": len(traces),
            "output_path": output_path,
            "checkpoint_count": checkpoint_count,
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


def extract_traces_for_hour(
    project_name: str,
    hour_path: str,
    access_key: str,
    secret_key: str,
) -> List[Dict]:
    """Extract trace data for a single hour from GCS."""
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

    query = f"""
    WITH filtered AS (
        SELECT id, trace_id, extra, inputs, start_time, name
        FROM read_parquet('{partition_path}', union_by_name=true)
        WHERE is_root = true
    )
    SELECT
        id,
        trace_id,
        json_extract_string(extra, '$.metadata.user_id') AS user_id,
        json_extract_string(inputs, '$.messages[0].id') AS first_message_id,
        start_time,
        name
    FROM filtered
    WHERE json_extract_string(inputs, '$.messages[0].id') IS NOT NULL
    """

    try:
        result = con.execute(query).fetchall()
        con.close()

        columns = [
            "id",
            "trace_id",
            "user_id",
            "first_message_id",
            "start_time",
            "name",
        ]
        traces = []
        for row in result:
            trace = dict(zip(columns, row))
            # Convert datetime to string
            if trace.get("start_time"):
                trace["start_time"] = str(trace["start_time"])
            traces.append(trace)

        return traces

    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return []
        raise


def lookup_checkpoints_for_traces(
    traces: List[Dict],
) -> tuple[List[Dict], int]:
    """
    Look up checkpoints for traces using Supabase.

    Returns:
        Tuple of (updated traces, count of traces with checkpoints)
    """
    from collections import defaultdict
    from supabase import create_client

    url = os.environ.get("SUPABASE_PROJECT_URL")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")

    if not url or not key:
        # Skip checkpoint lookup if credentials not available
        for trace in traces:
            trace["has_checkpoint"] = False
            trace["checkpoint_path"] = ""
            trace["checkpoint_created_at"] = ""
        return traces, 0

    supabase = create_client(url, key)

    # Group by user_id
    user_ids = set(t.get("user_id") for t in traces if t.get("user_id"))

    # Fetch checkpoints for all users
    user_checkpoints: Dict[str, Dict[str, Dict]] = {}
    for user_id in user_ids:
        try:
            response = supabase.storage.from_(CHECKPOINT_BUCKET).list(
                user_id, {"limit": 1000}
            )
            if response:
                checkpoints = {}
                for file in response:
                    name = file.get("name", "")
                    if name.startswith("checkpoint_") and name.endswith(".xlsx"):
                        message_id = name[len("checkpoint_") : -len(".xlsx")]
                        checkpoints[message_id] = {
                            "path": f"{user_id}/{name}",
                            "created_at": file.get("created_at", ""),
                        }
                user_checkpoints[user_id] = checkpoints
        except Exception:
            user_checkpoints[user_id] = {}

    # Match traces to checkpoints
    checkpoint_count = 0
    for trace in traces:
        user_id = trace.get("user_id")
        first_message_id = trace.get("first_message_id")

        if user_id and first_message_id:
            checkpoints = user_checkpoints.get(user_id, {})
            checkpoint = checkpoints.get(first_message_id)

            if checkpoint:
                checkpoint_count += 1
                trace["has_checkpoint"] = True
                trace["checkpoint_path"] = checkpoint["path"]
                trace["checkpoint_created_at"] = checkpoint.get("created_at", "")
            else:
                trace["has_checkpoint"] = False
                trace["checkpoint_path"] = ""
                trace["checkpoint_created_at"] = ""
        else:
            trace["has_checkpoint"] = False
            trace["checkpoint_path"] = ""
            trace["checkpoint_created_at"] = ""

    return traces, checkpoint_count


def write_traces_to_gcs(
    traces: List[Dict],
    project_name: str,
    hour_path: str,
    access_key: str,
    secret_key: str,
    include_checkpoints: bool = True,
) -> str:
    """
    Write traces to GCS as a Parquet file.

    Output path: gs://{TRACE_BUCKET}/{OUTPUT_BASE_PATH}/{project}/{date}/{hour}.parquet

    Args:
        traces: List of trace dicts to write
        project_name: Project name (e.g., 'longcut-web')
        hour_path: Hour path (e.g., '2025-11-10_11-12')
        access_key: GCS HMAC access key
        secret_key: GCS HMAC secret key
        include_checkpoints: Whether to include checkpoint columns

    Returns:
        GCS path where the file was written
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
        "id",
        "trace_id",
        "user_id",
        "first_message_id",
        "start_time",
        "name",
    ]
    checkpoint_columns = ["has_checkpoint", "checkpoint_path", "checkpoint_created_at"]

    if include_checkpoints:
        columns = base_columns + checkpoint_columns
    else:
        columns = base_columns

    # Create DataFrame with only the columns we want
    df = pd.DataFrame(traces)
    # Ensure all columns exist (fill missing with defaults)
    for col in columns:
        if col not in df.columns:
            df[col] = "" if col != "has_checkpoint" else False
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
    skip_checkpoint_lookup: bool = False,
    dry_run: bool = False,
):
    """
    Extract conversation init files (checkpoints) for traces.

    Usage:
        # Single date, all hours
        modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24

        # Single date, specific hours
        modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24 --start-hour 14 --end-hour 14

        # Date range
        modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --start-date 2025-11-20 --end-date 2025-11-24

        # Dry run (show what would be processed)
        modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24 --dry-run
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
    print("EXTRACT CONVERSATION INIT FILES")
    print("=" * 80)
    print(f"Project: {project}")
    print(f"Date range: {start_dt.date()} to {end_dt.date()}")
    print(f"Hours: {start_hour:02d}:00 to {end_hour:02d}:59")
    print(f"Skip checkpoint lookup: {skip_checkpoint_lookup}")
    print()
    print(
        f"Output: gs://shortcut-training-data/langsmith-traces/trace_conversion/{project}/"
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
    total_checkpoints = 0
    output_paths = []
    errors = []

    for result in process_hour_partition_init_files.map(
        [project] * len(all_hours),
        all_hours,
        [skip_checkpoint_lookup] * len(all_hours),
    ):
        if result["status"] == "success":
            total_traces += result.get("trace_count", 0)
            total_checkpoints += result.get("checkpoint_count", 0)
            if result.get("output_path"):
                output_paths.append(result["output_path"])
            print(
                f"  [SUCCESS] {result['hour_path']}: {result['trace_count']} traces"
                + (
                    f", {result.get('checkpoint_count', 0)} with checkpoints"
                    if not skip_checkpoint_lookup
                    else ""
                )
            )
        else:
            errors.append(result)
            print(
                f"  [ERROR] {result['hour_path']}: {result.get('error', 'Unknown error')}"
            )

    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)
    print(f"Total traces: {total_traces}")
    if not skip_checkpoint_lookup:
        print(f"Total with checkpoints: {total_checkpoints}")
    print(f"Output files written: {len(output_paths)}")
    if errors:
        print(f"Failed hours: {len(errors)}")
    print(
        f"\nOutput: gs://shortcut-training-data/langsmith-traces/trace_conversion/{project}/"
    )
