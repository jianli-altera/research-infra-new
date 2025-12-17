"""
Modal worker for creating trace metadata with user subscription tier.

Reads directly from raw LangSmith trace parquet files (ground truth), extracts
trace_id and user_id, and looks up user plans from Supabase.

Input:
    gs://shortcut-training-data/langsmith-traces/production/{project}/{hour}/*.parquet

Output:
    gs://shortcut-training-data/langsmith-traces/trace_init_data/trace_metadata/
    └── {date}.parquet

Note: The {date} in the output path is the PARTITION date (from hour_path), not the
trace's start_time. This matches how first_query_worker and checkpoint_downloader
store files in trace_init_data/{date}/{trace_id}/.

Each row contains:
    - trace_id: str
    - user_id: str
    - user_plan: str ("free", "shortcut-pro", enterprise plan_id, etc.)
    - start_time: str (actual trace start time, may differ from partition date)
    - run_name: str
    - init_data_bucket: str (GCS bucket name)
    - init_data_path: str (path to trace init data directory)
    - has_first_query: bool
    - has_checkpoint: bool
    - has_attachments: bool
    - attachment_count: int
    - num_llm_runs: int (number of LLM runs in the trace, indicates conversation depth)

Usage:
    # Single date (processes both longcut and longcut-web projects)
    modal run --env longdev data-pipeline/src/workers/trace_metadata_worker.py --date 2025-12-04

    # Date range
    modal run --env longdev data-pipeline/src/workers/trace_metadata_worker.py \\
        --start-date 2025-12-01 --end-date 2025-12-04

    # Single project only
    modal run --env longdev data-pipeline/src/workers/trace_metadata_worker.py \\
        --date 2025-12-04 --project longcut-web

    # Specific hours
    modal run --env longdev data-pipeline/src/workers/trace_metadata_worker.py \\
        --date 2025-12-04 --start-hour 14 --end-hour 18

    # Dry run (show what would be processed)
    modal run --env longdev data-pipeline/src/workers/trace_metadata_worker.py \\
        --date 2025-12-04 --dry-run
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List, Set

import modal

if TYPE_CHECKING:
    pass

# Modal app for trace metadata
app = modal.App("trace-metadata-worker")

# Create image with all required dependencies
metadata_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
    "pyarrow>=14.0.0",
    "supabase>=2.0.0",
)

# GCS bucket
TRACE_BUCKET = "shortcut-training-data"

# Input paths for raw traces
PROJECTS = {
    "longcut": "langsmith-traces/production/longcut",
    "longcut-web": "langsmith-traces/production/longcut-web",
}

# Base path for trace init data (where first_query.json, checkpoints, etc. are stored)
TRACE_INIT_BASE_PATH = "langsmith-traces/trace_init_data"

# Output path for trace metadata
OUTPUT_PATH = "langsmith-traces/trace_init_data/trace_metadata"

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


def get_user_plans_batch(supabase, user_ids: List[str]) -> Dict[str, str]:
    """
    Get subscription plans for multiple users from Supabase.

    Args:
        supabase: Supabase client
        user_ids: List of user IDs to look up

    Returns:
        Dict mapping user_id -> plan_id ("free", "shortcut-pro", enterprise plan, etc.)
    """
    if not user_ids:
        return {}

    user_plans: Dict[str, str] = {uid: "free" for uid in user_ids}

    # 1. Batch query direct subscriptions
    try:
        result = (
            supabase.table("subscriptions")
            .select("user_id, plan_id, status")
            .in_("user_id", list(user_ids))
            .in_("status", ["active", "trialing"])
            .execute()
        )

        if result.data:
            for row in result.data:
                user_id = row.get("user_id")
                plan_id = row.get("plan_id")
                if user_id and plan_id:
                    user_plans[user_id] = plan_id
    except Exception as e:
        print(f"Warning: Failed to query subscriptions: {e}")

    # 2. Query enterprise contracts for users still marked as "free"
    free_users = [uid for uid, plan in user_plans.items() if plan == "free"]

    if free_users:
        try:
            # Get all enterprise contracts and check membership
            result = (
                supabase.table("enterprise_contracts")
                .select("member_user_ids, subscription:subscriptions(plan_id, status)")
                .execute()
            )

            if result.data:
                for contract in result.data:
                    member_ids = contract.get("member_user_ids") or []
                    subscription = contract.get("subscription")

                    if not subscription:
                        continue

                    status = subscription.get("status")
                    plan_id = subscription.get("plan_id")

                    if status not in ["active", "trialing"] or not plan_id:
                        continue

                    # Check which free users are in this contract
                    for user_id in free_users:
                        if user_id in member_ids:
                            user_plans[user_id] = plan_id

        except Exception as e:
            print(f"Warning: Failed to query enterprise_contracts: {e}")

    return user_plans


def check_init_data_for_date(
    date_str: str,
    trace_ids: Set[str],
    access_key: str,
    secret_key: str,
) -> Dict[str, Dict]:
    """
    Check what init data files exist for traces on a given date.

    Args:
        date_str: Date string (e.g., '2025-11-24')
        trace_ids: Set of trace IDs to check
        access_key: GCS access key
        secret_key: GCS secret key

    Returns:
        Dict mapping trace_id -> {has_first_query, has_checkpoint, has_attachments, attachment_count}
    """
    import duckdb

    # Initialize with defaults
    result: Dict[str, Dict] = {}
    for tid in trace_ids:
        result[tid] = {
            "has_first_query": False,
            "has_checkpoint": False,
            "has_attachments": False,
            "attachment_count": 0,
        }

    if not trace_ids:
        return result

    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)

    date_path = f"s3://{TRACE_BUCKET}/{TRACE_INIT_BASE_PATH}/{date_str}"

    try:
        files_result = con.execute(f"""
            SELECT file FROM glob('{date_path}/**/*')
        """).fetchall()
    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return result
        raise

    con.close()

    if not files_result:
        return result

    # Parse file paths
    for (file_path,) in files_result:
        parts = file_path.split("/")

        try:
            date_idx = parts.index(date_str)
            trace_id = parts[date_idx + 1]
            remaining = "/".join(parts[date_idx + 2 :])
        except (ValueError, IndexError):
            continue

        if trace_id not in trace_ids:
            continue

        if remaining == "first_query.json":
            result[trace_id]["has_first_query"] = True
        elif remaining == "initial.xlsx" or remaining.startswith("checkpoint_"):
            result[trace_id]["has_checkpoint"] = True
        elif remaining.startswith("attachments/"):
            result[trace_id]["has_attachments"] = True
            result[trace_id]["attachment_count"] += 1

    return result


@app.function(
    image=metadata_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=1800,  # 30 min per hour
    memory=4096,
    retries=2,
    max_containers=100,  # Limit concurrent workers
)
def process_hour_partition(
    project_name: str,
    hour_path: str,
) -> Dict[str, Any]:
    """
    Process a single hour of traces and extract metadata.

    Only includes traces that have a valid first query (same criteria as first_query_worker).

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        hour_path: Hour directory name (e.g., '2025-11-10_11-12')

    Returns:
        Dict with processing results including list of trace data
    """
    import json

    import duckdb

    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": "GCS credentials not found",
            "traces": [],
        }

    print(f"[{hour_path}] Extracting traces for {project_name}")

    base_path = PROJECTS[project_name]
    partition_path = f"gs://{TRACE_BUCKET}/{base_path}/{hour_path}/**/*.parquet"

    # Parse date from hour_path (e.g., '2025-11-24_14-15' -> '2025-11-24')
    date_str = hour_path.split("_")[0]

    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)

    # Query root traces with LLM run counts
    # Uses a CTE to count LLM runs per trace, then joins with root trace data
    query = f"""
    WITH llm_counts AS (
        SELECT trace_id, COUNT(*) as num_llm_runs
        FROM read_parquet('{partition_path}', union_by_name=true)
        WHERE run_type = 'llm'
        GROUP BY trace_id
    )
    SELECT
        r.trace_id,
        json_extract_string(r.extra, '$.metadata.user_id') AS user_id,
        json_extract(r.inputs, '$.messages[0]') AS first_message,
        r.start_time,
        r.name,
        COALESCE(l.num_llm_runs, 0) AS num_llm_runs
    FROM read_parquet('{partition_path}', union_by_name=true) r
    LEFT JOIN llm_counts l ON r.trace_id = l.trace_id
    WHERE r.is_root = true
    """

    try:
        result = con.execute(query).fetchall()
        con.close()

        traces = []
        skipped = 0
        for row in result:
            trace_id, user_id, first_message_json, start_time, name, num_llm_runs = row

            # Apply same filtering as first_query_worker:
            # Skip if no first message
            if not first_message_json:
                skipped += 1
                continue

            # Parse first message
            try:
                first_message = json.loads(first_message_json)
            except (json.JSONDecodeError, TypeError):
                skipped += 1
                continue

            # Skip if first_message is not a dict
            if not isinstance(first_message, dict):
                skipped += 1
                continue

            # Extract query from additional_kwargs
            additional_kwargs = first_message.get("additional_kwargs") or {}
            if not isinstance(additional_kwargs, dict):
                skipped += 1
                continue

            user_query = additional_kwargs.get("query", "")

            # Skip if no query
            if not user_query:
                skipped += 1
                continue

            start_time_str = str(start_time) if start_time else ""

            # Use partition date (date_str) for init_data_path to match first_query_worker
            # and checkpoint_downloader which use hour_path.split("_")[0]
            # Build init_data_path: langsmith-traces/trace_init_data/{date}/{trace_id}
            init_data_path = f"{TRACE_INIT_BASE_PATH}/{date_str}/{trace_id}"
            traces.append(
                {
                    "trace_id": trace_id,
                    "user_id": user_id or "",
                    "start_time": start_time_str,
                    "run_name": name or "",
                    "init_data_bucket": TRACE_BUCKET,
                    "init_data_path": init_data_path,
                    "partition_date": date_str,  # Track partition date for grouping
                    "num_llm_runs": num_llm_runs or 0,
                }
            )

        print(
            f"[{hour_path}] Extracted {len(traces)} traces (skipped {skipped} without valid query)"
        )

        return {
            "status": "success",
            "hour_path": hour_path,
            "trace_count": len(traces),
            "traces": traces,
        }

    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return {
                "status": "success",
                "hour_path": hour_path,
                "trace_count": 0,
                "traces": [],
            }

        import traceback

        error_trace = traceback.format_exc()
        print(f"[{hour_path}] Error: {e}")
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": str(e),
            "traceback": error_trace,
            "traces": [],
        }


@app.function(
    image=metadata_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=3600,  # 1 hour
    memory=8192,
    retries=2,
)
def run_pipeline(
    projects: List[str],
    hour_paths: List[str],
) -> Dict[str, Any]:
    """
    Run the full pipeline: extract traces, lookup user plans, write to GCS.

    This is the main orchestrator function that runs entirely in Modal.
    Processes all specified projects.
    """
    import duckdb
    import pandas as pd
    from supabase import create_client

    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")
    supabase_url = os.environ.get("SUPABASE_PROJECT_URL")
    supabase_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")

    if not all([access_key, secret_key, supabase_url, supabase_key]):
        return {
            "status": "error",
            "error": "Required credentials not found",
        }

    # Phase 1: Extract traces from raw parquet (parallel)
    # Process all projects x all hours
    all_project_hours = []
    for project in projects:
        for hour_path in hour_paths:
            all_project_hours.append((project, hour_path))

    print(
        f"Phase 1: Extracting traces from {len(projects)} projects x {len(hour_paths)} hours = {len(all_project_hours)} partitions..."
    )
    print()

    all_traces = []
    errors = []

    for result in process_hour_partition.map(
        [ph[0] for ph in all_project_hours],
        [ph[1] for ph in all_project_hours],
    ):
        if result["status"] == "success":
            all_traces.extend(result.get("traces", []))
            if result.get("trace_count", 0) > 0:
                print(
                    f"  [SUCCESS] {result['hour_path']}: {result['trace_count']} traces"
                )
        else:
            errors.append(result)
            print(
                f"  [ERROR] {result['hour_path']}: {result.get('error', 'Unknown error')}"
            )

    print()
    print(f"Total traces extracted: {len(all_traces)}")

    if not all_traces:
        return {
            "status": "success",
            "total_traces": 0,
            "unique_users": 0,
            "dates_written": [],
            "plan_distribution": {},
            "errors": errors,
        }

    # Phase 2: Look up user plans from Supabase
    user_ids = list(set(t["user_id"] for t in all_traces if t["user_id"]))
    print(f"Unique users: {len(user_ids)}")

    print("\nPhase 2: Looking up user plans from Supabase...")
    supabase = create_client(supabase_url, supabase_key)
    user_plans = get_user_plans_batch(supabase, user_ids)

    # Add user_plan to each trace
    for trace in all_traces:
        trace["user_plan"] = user_plans.get(trace["user_id"], "free")

    # Count plan distribution
    plan_counts: Dict[str, int] = {}
    for trace in all_traces:
        plan = trace["user_plan"]
        plan_counts[plan] = plan_counts.get(plan, 0) + 1

    print("\nPlan distribution:")
    for plan, count in sorted(plan_counts.items(), key=lambda x: -x[1]):
        print(f"  - {plan}: {count}")

    # Phase 3: Check init data existence
    print("\nPhase 3: Checking init data file existence...")

    # Group traces by partition_date (matches how files are stored)
    traces_by_date: Dict[str, List[Dict]] = {}
    for trace in all_traces:
        date_val = trace.get("partition_date", "")
        if date_val:
            if date_val not in traces_by_date:
                traces_by_date[date_val] = []
            traces_by_date[date_val].append(trace)

    # Check init data for each date
    for date_val, date_traces in traces_by_date.items():
        trace_ids = set(t["trace_id"] for t in date_traces)
        init_data = check_init_data_for_date(
            date_str=date_val,
            trace_ids=trace_ids,
            access_key=access_key,
            secret_key=secret_key,
        )

        # Add init data flags to traces
        for trace in date_traces:
            tid = trace["trace_id"]
            trace.update(
                init_data.get(
                    tid,
                    {
                        "has_first_query": False,
                        "has_checkpoint": False,
                        "has_attachments": False,
                        "attachment_count": 0,
                    },
                )
            )

        # Count stats
        has_fq = sum(1 for t in date_traces if t.get("has_first_query"))
        has_cp = sum(1 for t in date_traces if t.get("has_checkpoint"))
        has_att = sum(1 for t in date_traces if t.get("has_attachments"))
        print(
            f"  [{date_val}] {len(date_traces)} traces: first_query={has_fq}, checkpoint={has_cp}, attachments={has_att}"
        )

    # Phase 4: Write parquet files to GCS
    print("\nPhase 4: Writing parquet files to GCS...")

    df = pd.DataFrame(all_traces)

    columns = [
        "trace_id",
        "user_id",
        "user_plan",
        "start_time",
        "run_name",
        "init_data_bucket",
        "init_data_path",
        "has_first_query",
        "has_checkpoint",
        "has_attachments",
        "attachment_count",
        "partition_date",
        "num_llm_runs",
    ]
    df = df[columns]

    # Use partition_date for grouping output files (matches how trace_init_data files are stored)
    df["date"] = df["partition_date"]

    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)

    dates_written = []
    for date_val in df["date"].unique():
        if not date_val:
            continue

        date_df = df[df["date"] == date_val].drop(columns=["date", "partition_date"])
        output_file = f"{OUTPUT_PATH}/{date_val}.parquet"
        gcs_path = f"s3://{TRACE_BUCKET}/{output_file}"

        con.register("date_df", date_df)
        con.execute(f"""
            COPY date_df
            TO '{gcs_path}'
            (FORMAT PARQUET, COMPRESSION 'snappy')
        """)
        con.unregister("date_df")

        dates_written.append(date_val)
        print(f"  Written {len(date_df)} traces to {output_file}")

    con.close()

    return {
        "status": "success",
        "total_traces": len(all_traces),
        "unique_users": len(user_ids),
        "dates_written": dates_written,
        "plan_distribution": plan_counts,
        "errors": errors,
    }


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
    project: str = None,
    date: str = None,
    start_date: str = None,
    end_date: str = None,
    start_hour: int = 0,
    end_hour: int = 23,
    dry_run: bool = False,
):
    """
    Generate trace metadata parquet files with user subscription tier.

    Reads from raw LangSmith trace parquet files (ground truth), extracts trace
    metadata, and looks up user plans from Supabase.

    By default, processes both 'longcut-web' and 'longcut' projects.

    Usage:
        # Single date (both projects)
        modal run --env longdev data-pipeline/src/workers/trace_metadata_worker.py --date 2025-11-24

        # Date range (both projects)
        modal run --env longdev data-pipeline/src/workers/trace_metadata_worker.py --start-date 2025-11-20 --end-date 2025-11-24

        # Single project only
        modal run --env longdev data-pipeline/src/workers/trace_metadata_worker.py --date 2025-11-24 --project longcut-web

        # Specific hours
        modal run --env longdev data-pipeline/src/workers/trace_metadata_worker.py --date 2025-11-24 --start-hour 14 --end-hour 18

        # Dry run
        modal run --env longdev data-pipeline/src/workers/trace_metadata_worker.py --date 2025-11-24 --dry-run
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

    # Determine which projects to process
    if project:
        projects = [project]
    else:
        projects = list(PROJECTS.keys())  # Both 'longcut' and 'longcut-web'

    print("=" * 80)
    print("GENERATE TRACE METADATA WITH USER TIER")
    print("=" * 80)
    print(f"Projects: {', '.join(projects)}")
    print(f"Date range: {start_dt.date()} to {end_dt.date()}")
    print(f"Hours: {start_hour:02d}:00 to {end_hour:02d}:59")
    print()
    print("Input paths:")
    for p in projects:
        print(f"  - gs://{TRACE_BUCKET}/{PROJECTS[p]}/{{hour}}/*.parquet")
    print(f"Output: gs://{TRACE_BUCKET}/{OUTPUT_PATH}/{{date}}.parquet")
    print()

    # Generate all hour partitions
    all_hours = generate_hour_partitions(start_dt, end_dt, start_hour, end_hour)
    print(f"Total hour partitions per project: {len(all_hours)}")
    print(f"Total partitions to process: {len(all_hours) * len(projects)}")

    if dry_run:
        print("\n[DRY RUN] Would process the following hours:")
        for i, h in enumerate(all_hours[:20]):
            print(f"  {i + 1}. {h}")
        if len(all_hours) > 20:
            print(f"  ... and {len(all_hours) - 20} more")
        print(f"\nFor projects: {', '.join(projects)}")
        return

    # Run the full pipeline in Modal
    print("\nStarting pipeline in Modal...")
    result = run_pipeline.remote(projects, all_hours)

    if result["status"] == "error":
        print(f"\nError: {result.get('error', 'Unknown error')}")
        return

    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)
    print(f"Total traces: {result['total_traces']}")
    print(f"Unique users: {result['unique_users']}")
    print(f"Dates written: {len(result['dates_written'])}")
    print("\nPlan distribution:")
    for plan, count in sorted(result["plan_distribution"].items(), key=lambda x: -x[1]):
        print(f"  - {plan}: {count}")
    if result.get("errors"):
        print(f"Errors: {len(result['errors'])}")
    print(f"\nOutput: gs://{TRACE_BUCKET}/{OUTPUT_PATH}/")
