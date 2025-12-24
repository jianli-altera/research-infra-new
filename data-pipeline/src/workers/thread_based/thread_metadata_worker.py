"""
Modal worker for creating thread metadata with user subscription tier.

Reads directly from raw LangSmith trace parquet files, extracts thread_id
(from extra.metadata.thread_id), groups traces by thread, and looks up
user plans from Supabase.

Key difference from trace_metadata_worker:
- Groups traces by thread_id instead of treating each trace_id independently
- Creates thread-level aggregations (trace count, time range, etc.)

Input:
    gs://shortcut-training-data/langsmith-traces/production/{project}/{hour}/*.parquet

Output:
    gs://shortcut-training-data/langsmith-traces/thread_init_data/thread_metadata/
    └── {date}.parquet

Each row contains:
    - thread_id: str (primary key)
    - user_id: str
    - user_plan: str ("free", "shortcut-pro", enterprise plan_id, etc.)
    - trace_count: int (number of traces in this thread)
    - trace_ids: list[str] (all trace_ids belonging to this thread)
    - first_trace_time: str (earliest trace start_time)
    - last_trace_time: str (latest trace start_time)
    - partition_date: str (date used for output organization)

Usage:
    # Single date (processes both longcut and longcut-web projects)
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_metadata_worker.py --date 2025-12-04

    # Date range
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_metadata_worker.py \\
        --start-date 2025-12-01 --end-date 2025-12-04

    # Single project only
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_metadata_worker.py \\
        --date 2025-12-04 --project longcut-web

    # Dry run (show what would be processed)
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_metadata_worker.py \\
        --date 2025-12-04 --dry-run
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Set

import modal

# Modal app for thread metadata
app = modal.App("thread-metadata-worker")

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

# Base path for thread init data
THREAD_INIT_BASE_PATH = "langsmith-traces/thread_init_data"

# Output path for thread metadata
OUTPUT_PATH = "langsmith-traces/thread_init_data/thread_metadata"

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
    """Parse hour_path into date and hour parts.

    Args:
        hour_path: e.g., "2025-11-24_14-15"

    Returns:
        Tuple of (date_str, hour_part) e.g., ("2025-11-24", "14-15")
    """
    date_str = hour_path.split("_")[0]
    hour_part = hour_path.replace(date_str + "_", "")
    return date_str, hour_part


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

                    for user_id in free_users:
                        if user_id in member_ids:
                            user_plans[user_id] = plan_id

        except Exception as e:
            print(f"Warning: Failed to query enterprise_contracts: {e}")

    return user_plans


# =============================================================================
# Core Worker Functions
# =============================================================================


@app.function(
    image=metadata_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=1800,  # 30 min per hour
    memory=4096,
    retries=2,
    max_containers=100,
)
def process_hour_partition(
    project_name: str,
    hour_path: str,
) -> Dict[str, Any]:
    """
    Process a single hour of traces and extract thread metadata.

    Groups traces by thread_id and extracts thread-level information.

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        hour_path: Hour directory name (e.g., '2025-11-10_11-12')

    Returns:
        Dict with processing results including list of thread data
    """
    import duckdb

    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": "GCS credentials not found",
            "threads": [],
        }

    print(f"[{hour_path}] Extracting threads for {project_name}")

    base_path = PROJECTS[project_name]
    partition_path = f"gs://{TRACE_BUCKET}/{base_path}/{hour_path}/**/*.parquet"
    date_str, _ = parse_hour_path(hour_path)

    con = duckdb.connect(":memory:")
    setup_duckdb_gcs(con, access_key, secret_key)

    # Query root traces - extract thread_id from metadata
    query = f"""
    SELECT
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

        # Group traces by thread_id
        threads_map: Dict[str, Dict] = {}
        skipped = 0

        for row in result:
            trace_id, thread_id, user_id, first_message_json, start_time, name = row

            # Skip if no thread_id - fall back to trace_id as thread_id
            if not thread_id:
                thread_id = trace_id  # Use trace_id as fallback

            # Apply same filtering as trace-based: skip if no valid first query
            if not first_message_json:
                skipped += 1
                continue

            try:
                first_message = json.loads(first_message_json)
            except (json.JSONDecodeError, TypeError):
                skipped += 1
                continue

            if not isinstance(first_message, dict):
                skipped += 1
                continue

            additional_kwargs = first_message.get("additional_kwargs") or {}
            if not isinstance(additional_kwargs, dict):
                skipped += 1
                continue

            user_query = additional_kwargs.get("query", "")
            if not user_query:
                skipped += 1
                continue

            start_time_str = str(start_time) if start_time else ""

            # Add trace to thread
            if thread_id not in threads_map:
                threads_map[thread_id] = {
                    "thread_id": thread_id,
                    "user_id": user_id or "",
                    "trace_ids": [],
                    "trace_times": [],
                    "partition_date": date_str,
                }

            threads_map[thread_id]["trace_ids"].append(trace_id)
            threads_map[thread_id]["trace_times"].append(start_time_str)

        # Convert to list and compute aggregations
        threads = []
        for thread_data in threads_map.values():
            trace_times = sorted([t for t in thread_data["trace_times"] if t])

            thread = {
                "thread_id": thread_data["thread_id"],
                "user_id": thread_data["user_id"],
                "trace_count": len(thread_data["trace_ids"]),
                "trace_ids": thread_data["trace_ids"],
                "first_trace_time": trace_times[0] if trace_times else "",
                "last_trace_time": trace_times[-1] if trace_times else "",
                "partition_date": thread_data["partition_date"],
            }
            threads.append(thread)

        print(
            f"[{hour_path}] Extracted {len(threads)} threads from {len(result)} traces (skipped {skipped})"
        )

        return {
            "status": "success",
            "hour_path": hour_path,
            "thread_count": len(threads),
            "trace_count": len(result) - skipped,
            "threads": threads,
        }

    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return {
                "status": "success",
                "hour_path": hour_path,
                "thread_count": 0,
                "trace_count": 0,
                "threads": [],
            }

        import traceback

        error_trace = traceback.format_exc()
        print(f"[{hour_path}] Error: {e}")
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": str(e),
            "traceback": error_trace,
            "threads": [],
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
    Run the full pipeline: extract threads, lookup user plans, write to GCS.

    This is the main orchestrator function that runs entirely in Modal.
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

    # Phase 1: Extract threads from raw parquet (parallel)
    all_project_hours = []
    for project in projects:
        for hour_path in hour_paths:
            all_project_hours.append((project, hour_path))

    print(
        f"Phase 1: Extracting threads from {len(projects)} projects x {len(hour_paths)} hours..."
    )
    print()

    all_threads: Dict[str, Dict] = {}  # Dedupe by thread_id
    errors = []
    total_traces = 0

    for result in process_hour_partition.map(
        [ph[0] for ph in all_project_hours],
        [ph[1] for ph in all_project_hours],
    ):
        if result["status"] == "success":
            total_traces += result.get("trace_count", 0)
            for thread in result.get("threads", []):
                thread_id = thread["thread_id"]
                if thread_id in all_threads:
                    # Merge traces from same thread across hours
                    existing = all_threads[thread_id]
                    existing["trace_ids"].extend(thread["trace_ids"])
                    existing["trace_count"] = len(existing["trace_ids"])
                    # Update time range
                    all_times = [
                        existing["first_trace_time"],
                        existing["last_trace_time"],
                        thread["first_trace_time"],
                        thread["last_trace_time"],
                    ]
                    all_times = sorted([t for t in all_times if t])
                    if all_times:
                        existing["first_trace_time"] = all_times[0]
                        existing["last_trace_time"] = all_times[-1]
                else:
                    all_threads[thread_id] = thread

            if result.get("thread_count", 0) > 0:
                print(
                    f"  [SUCCESS] {result['hour_path']}: {result['thread_count']} threads, {result['trace_count']} traces"
                )
        else:
            errors.append(result)
            print(
                f"  [ERROR] {result['hour_path']}: {result.get('error', 'Unknown error')}"
            )

    threads_list = list(all_threads.values())
    print()
    print(f"Total threads extracted: {len(threads_list)}")
    print(f"Total traces: {total_traces}")

    if not threads_list:
        return {
            "status": "success",
            "total_threads": 0,
            "total_traces": 0,
            "unique_users": 0,
            "dates_written": [],
            "plan_distribution": {},
            "errors": errors,
        }

    # Phase 2: Look up user plans from Supabase
    user_ids = list(set(t["user_id"] for t in threads_list if t["user_id"]))
    print(f"Unique users: {len(user_ids)}")

    print("\nPhase 2: Looking up user plans from Supabase...")
    supabase = create_client(supabase_url, supabase_key)
    user_plans = get_user_plans_batch(supabase, user_ids)

    # Add user_plan to each thread
    for thread in threads_list:
        thread["user_plan"] = user_plans.get(thread["user_id"], "free")

    # Count plan distribution
    plan_counts: Dict[str, int] = {}
    for thread in threads_list:
        plan = thread["user_plan"]
        plan_counts[plan] = plan_counts.get(plan, 0) + 1

    print("\nPlan distribution:")
    for plan, count in sorted(plan_counts.items(), key=lambda x: -x[1]):
        print(f"  - {plan}: {count}")

    # Phase 3: Write parquet files to GCS
    print("\nPhase 3: Writing parquet files to GCS...")

    # Convert trace_ids list to JSON string for parquet storage
    for thread in threads_list:
        thread["trace_ids_json"] = json.dumps(thread["trace_ids"])

    df = pd.DataFrame(threads_list)

    columns = [
        "thread_id",
        "user_id",
        "user_plan",
        "trace_count",
        "trace_ids_json",
        "first_trace_time",
        "last_trace_time",
        "partition_date",
    ]
    df = df[columns]
    df = df.rename(columns={"trace_ids_json": "trace_ids"})

    # Group by partition_date for output files
    df["date"] = df["partition_date"]

    con = duckdb.connect(":memory:")
    setup_duckdb_gcs(con, access_key, secret_key)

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
        print(f"  Written {len(date_df)} threads to {output_file}")

    con.close()

    return {
        "status": "success",
        "total_threads": len(threads_list),
        "total_traces": total_traces,
        "unique_users": len(user_ids),
        "dates_written": dates_written,
        "plan_distribution": plan_counts,
        "errors": errors,
    }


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
    Generate thread metadata parquet files with user subscription tier.

    Reads from raw LangSmith trace parquet files, groups traces by thread_id,
    and looks up user plans from Supabase.

    Usage:
        # Single date (both projects)
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_metadata_worker.py --date 2025-11-24

        # Date range (both projects)
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_metadata_worker.py \\
            --start-date 2025-11-20 --end-date 2025-11-24

        # Single project only
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_metadata_worker.py \\
            --date 2025-11-24 --project longcut-web

        # Dry run
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_metadata_worker.py \\
            --date 2025-11-24 --dry-run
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
        projects = list(PROJECTS.keys())

    print("=" * 80)
    print("GENERATE THREAD METADATA WITH USER TIER")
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
    print(f"Total threads: {result['total_threads']}")
    print(f"Total traces: {result['total_traces']}")
    print(f"Unique users: {result['unique_users']}")
    print(f"Dates written: {len(result['dates_written'])}")
    print("\nPlan distribution:")
    for plan, count in sorted(result["plan_distribution"].items(), key=lambda x: -x[1]):
        print(f"  - {plan}: {count}")
    if result.get("errors"):
        print(f"Errors: {len(result['errors'])}")
    print(f"\nOutput: gs://{TRACE_BUCKET}/{OUTPUT_PATH}/")
