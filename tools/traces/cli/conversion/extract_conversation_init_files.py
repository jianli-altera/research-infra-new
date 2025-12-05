#!/usr/bin/env python3
"""
Extract conversation init files (checkpoints) for traces.

This script:
1. Extracts user_id and first_message_id from root trace rows
2. Checks Supabase for matching checkpoint files (checkpoint_{first_message_id}.xlsx)
3. Outputs a CSV with trace info and checkpoint status

Supports both local execution and parallel processing via Modal.

Usage:
    # Local execution - single date
    python extract_conversation_init_files.py --date 2025-11-24 output.csv

    # Local execution - date range
    python extract_conversation_init_files.py --start-date 2025-11-20 --end-date 2025-11-24 output.csv

    # Modal parallel execution
    python extract_conversation_init_files.py --date 2025-11-24 output.csv --modal

    # Skip checkpoint lookup (just extract trace data)
    python extract_conversation_init_files.py --date 2025-11-24 output.csv --skip-checkpoint-lookup

Environment variables:
    GCS_ACCESS_KEY_ID - GCS HMAC access key
    GCS_SECRET_ACCESS_KEY - GCS HMAC secret key
    SUPABASE_PROJECT_URL - Supabase project URL (for checkpoint lookup)
    SUPABASE_SERVICE_ROLE_KEY - Supabase service role key (for checkpoint lookup)
"""

import argparse
import csv
import os
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple

# GCS bucket configuration
BUCKET = "shortcut-training-data"
PROJECTS = {
    "longcut": "langsmith-traces/production/longcut",
    "longcut-web": "langsmith-traces/production/longcut-web",
}
DEFAULT_PROJECT = "longcut"

# Supabase bucket for checkpoints
CHECKPOINT_BUCKET = "longcut.blobs"

# Output CSV columns
OUTPUT_COLUMNS = [
    "id",
    "trace_id",
    "user_id",
    "first_message_id",
    "start_time",
    "name",
    "has_checkpoint",
    "checkpoint_path",
    "checkpoint_created_at",
]


def setup_gcs_connection():
    """Set up DuckDB connection with GCS credentials."""
    import duckdb

    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")

    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

    if not access_key or not secret_key:
        raise ValueError(
            "GCS_ACCESS_KEY_ID and GCS_SECRET_ACCESS_KEY environment variables required"
        )

    con.execute(f"SET s3_access_key_id='{access_key}';")
    con.execute(f"SET s3_secret_access_key='{secret_key}';")
    con.execute("SET s3_endpoint='storage.googleapis.com';")
    con.execute("SET s3_url_style='path';")

    return con


def get_supabase_client():
    """Create Supabase client from environment variables."""
    from supabase import create_client

    url = os.environ.get("SUPABASE_PROJECT_URL")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")

    if not url or not key:
        raise ValueError(
            "SUPABASE_PROJECT_URL and SUPABASE_SERVICE_ROLE_KEY environment variables required"
        )

    return create_client(url, key)


def get_hourly_partitions(
    date: datetime,
    start_hour: int = 0,
    end_hour: int = 23,
    project: str = DEFAULT_PROJECT,
) -> List[str]:
    """Get hourly partition paths for a given date and hour range."""
    base_path = PROJECTS[project]
    partitions = []
    for hour in range(start_hour, end_hour + 1):
        next_hour = (hour + 1) % 24
        partition = f"{date.strftime('%Y-%m-%d')}_{hour:02d}-{next_hour:02d}"
        partitions.append(f"gs://{BUCKET}/{base_path}/{partition}/**/*.parquet")
    return partitions


def extract_traces_from_partition(
    con,
    partition_path: str,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Extract trace data from a single partition.

    Returns list of dicts with: id, trace_id, user_id, first_message_id, start_time, name
    """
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
    {f"LIMIT {limit}" if limit else ""}
    """

    try:
        result = con.execute(query).fetchall()
        columns = [
            "id",
            "trace_id",
            "user_id",
            "first_message_id",
            "start_time",
            "name",
        ]
        return [dict(zip(columns, row)) for row in result]
    except Exception as e:
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return []
        raise


def extract_traces_local(
    start_date: datetime,
    end_date: datetime,
    project: str = DEFAULT_PROJECT,
    start_hour: int = 0,
    end_hour: int = 23,
    limit: Optional[int] = None,
) -> Tuple[List[Dict], int]:
    """
    Extract traces locally (non-Modal) with progress logging.

    Returns:
        Tuple of (list of trace dicts, total count)
    """
    import time

    print(f"Processing date range: {start_date.date()} to {end_date.date()}")
    print(f"Source: gs://{BUCKET}/{PROJECTS[project]}")
    print(f"Hours: {start_hour:02d}:00 to {end_hour:02d}:59")
    if limit:
        print(f"Limit: {limit} rows")

    con = setup_gcs_connection()

    # Build list of all partition paths
    all_paths = []
    current = start_date
    while current <= end_date:
        paths = get_hourly_partitions(current, start_hour, end_hour, project)
        all_paths.extend(paths)
        current += timedelta(days=1)

    print(f"Total partitions to scan: {len(all_paths)}")
    print("Processing partitions...")

    all_traces = []
    remaining_limit = limit

    for i, path in enumerate(all_paths):
        if remaining_limit is not None and remaining_limit <= 0:
            break

        partition_name = path.split("/")[-2]
        print(f"  [{i + 1}/{len(all_paths)}] {partition_name}...", end=" ", flush=True)
        start_time = time.time()

        try:
            traces = extract_traces_from_partition(con, path, remaining_limit)
            all_traces.extend(traces)

            if remaining_limit is not None:
                remaining_limit -= len(traces)

            elapsed = time.time() - start_time
            print(f"{len(traces)} rows ({elapsed:.1f}s)")

        except Exception as e:
            print(f"skipped ({e})")

    con.close()

    print(f"\nTotal traces extracted: {len(all_traces)}")
    return all_traces, len(all_traces)


def fetch_user_checkpoints(
    supabase,
    user_id: str,
) -> Dict[str, Dict]:
    """
    Fetch all checkpoint files for a user from Supabase.

    Returns:
        Dict mapping checkpoint filename (without prefix/suffix) to file info
    """
    try:
        response = supabase.storage.from_(CHECKPOINT_BUCKET).list(
            user_id, {"limit": 1000}
        )
    except Exception as e:
        return {}

    if not response:
        return {}

    checkpoints = {}
    for file in response:
        name = file.get("name", "")
        if name.startswith("checkpoint_") and name.endswith(".xlsx"):
            # Extract message_id from checkpoint_{message_id}.xlsx
            message_id = name[len("checkpoint_") : -len(".xlsx")]
            checkpoints[message_id] = {
                "folder": user_id,
                "filename": name,
                "created_at": file.get("created_at"),
                "size": file.get("metadata", {}).get("size", 0),
                "path": f"{user_id}/{name}",
            }

    return checkpoints


def lookup_checkpoints(
    traces: List[Dict],
    max_workers: int = 10,
) -> List[Dict]:
    """
    Look up checkpoints for all traces in parallel.

    Adds has_checkpoint, checkpoint_path, checkpoint_created_at to each trace.
    """
    print("\nLooking up checkpoints in Supabase...")

    supabase = get_supabase_client()

    # Group traces by user_id
    user_message_ids: Dict[str, Set[str]] = defaultdict(set)
    for trace in traces:
        user_id = trace.get("user_id")
        first_message_id = trace.get("first_message_id")
        if user_id and first_message_id:
            user_message_ids[user_id].add(first_message_id)

    print(f"Unique users to check: {len(user_message_ids)}")

    # Fetch checkpoints in parallel
    user_checkpoints: Dict[str, Dict[str, Dict]] = {}

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(fetch_user_checkpoints, supabase, user_id): user_id
            for user_id in user_message_ids.keys()
        }

        completed = 0
        for future in as_completed(futures):
            user_id = futures[future]
            try:
                checkpoints = future.result()
                user_checkpoints[user_id] = checkpoints
            except Exception as e:
                user_checkpoints[user_id] = {}

            completed += 1
            if completed % 100 == 0:
                print(f"  Fetched {completed}/{len(user_message_ids)} users...")

    print(f"  Fetched all {len(user_message_ids)} users")

    # Match traces to checkpoints
    found_count = 0
    for trace in traces:
        user_id = trace.get("user_id")
        first_message_id = trace.get("first_message_id")

        if not user_id or not first_message_id:
            trace["has_checkpoint"] = False
            trace["checkpoint_path"] = ""
            trace["checkpoint_created_at"] = ""
            continue

        checkpoints = user_checkpoints.get(user_id, {})
        checkpoint = checkpoints.get(first_message_id)

        if checkpoint:
            found_count += 1
            trace["has_checkpoint"] = True
            trace["checkpoint_path"] = checkpoint["path"]
            trace["checkpoint_created_at"] = checkpoint.get("created_at", "")
        else:
            trace["has_checkpoint"] = False
            trace["checkpoint_path"] = ""
            trace["checkpoint_created_at"] = ""

    print(f"Found {found_count} traces with checkpoints")
    return traces


def write_output(
    traces: List[Dict],
    output_path: str,
    include_checkpoints: bool = True,
):
    """Write traces to CSV output file."""
    columns = OUTPUT_COLUMNS if include_checkpoints else OUTPUT_COLUMNS[:6]

    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()

        for trace in traces:
            # Convert datetime to string if needed
            if trace.get("start_time") and hasattr(trace["start_time"], "isoformat"):
                trace["start_time"] = trace["start_time"].isoformat()
            writer.writerow(trace)

    print(f"\nOutput saved to: {output_path}")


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


def run_modal_extraction(
    project_name: str,
    start_date: datetime,
    end_date: datetime,
    start_hour: int = 0,
    end_hour: int = 23,
    skip_checkpoint_lookup: bool = False,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """
    Run distributed extraction on Modal.

    Each worker writes its output directly to GCS at:
    gs://shortcut-training-data/langsmith-traces/trace_conversion/{project}/{date}/{hour}.csv

    Returns:
        Summary dict with total_traces, total_checkpoints, output_paths, errors
    """
    from tools.traces.modal.config import app
    from tools.traces.modal.init_file_worker import process_hour_partition_init_files

    print(f"Project: {project_name}")
    print(f"Date range: {start_date.date()} to {end_date.date()}")
    print(f"Hours: {start_hour:02d}:00 to {end_hour:02d}:59")
    print(f"Skip checkpoint lookup: {skip_checkpoint_lookup}")
    print()
    print(
        f"Output: gs://shortcut-training-data/langsmith-traces/trace_conversion/{project_name}/"
    )
    print()

    # Generate all hour partitions
    all_hours = generate_hour_partitions(start_date, end_date, start_hour, end_hour)
    print(f"Total hour partitions: {len(all_hours)}")

    if dry_run:
        print("\n[DRY RUN] Would process the following hours:")
        for i, h in enumerate(all_hours[:20]):
            print(f"  {i + 1}. {h}")
        if len(all_hours) > 20:
            print(f"  ... and {len(all_hours) - 20} more")
        return {"status": "dry_run", "hours_to_process": len(all_hours)}

    # Submit workers
    print(f"\nSubmitting {len(all_hours)} workers to Modal...")
    print()

    total_traces = 0
    total_checkpoints = 0
    output_paths = []
    errors = []

    with app.run():
        for result in process_hour_partition_init_files.map(
            [project_name] * len(all_hours),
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
                    + (
                        f" -> {result.get('output_path', '')}"
                        if result.get("output_path")
                        else ""
                    )
                )
            else:
                errors.append(result)
                print(
                    f"  [ERROR] {result['hour_path']}: {result.get('error', 'Unknown error')}"
                )

    print()
    print(f"Total traces: {total_traces}")
    if not skip_checkpoint_lookup:
        print(f"Total with checkpoints: {total_checkpoints}")
    print(f"Output files written: {len(output_paths)}")
    if errors:
        print(f"Failed hours: {len(errors)}")

    return {
        "status": "success",
        "total_traces": total_traces,
        "total_checkpoints": total_checkpoints,
        "output_paths": output_paths,
        "errors": errors,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Extract conversation init files (checkpoints) for traces"
    )

    parser.add_argument(
        "output_path",
        nargs="?",
        help="Path for output CSV file (required for local mode, ignored for --modal)",
    )
    parser.add_argument("--date", help="Single date to process (YYYY-MM-DD)")
    parser.add_argument(
        "--start-date", help="Start date for range (YYYY-MM-DD), use with --end-date"
    )
    parser.add_argument("--end-date", help="End date for range (YYYY-MM-DD)")
    parser.add_argument(
        "--start-hour",
        type=int,
        default=0,
        help="Start hour (0-23) for filtering (default: 0)",
    )
    parser.add_argument(
        "--end-hour",
        type=int,
        default=23,
        help="End hour (0-23) for filtering (default: 23)",
    )
    parser.add_argument(
        "--project",
        choices=list(PROJECTS.keys()),
        default=DEFAULT_PROJECT,
        help=f"Project to read from (default: {DEFAULT_PROJECT})",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of rows to return (local mode only)",
    )
    parser.add_argument(
        "--skip-checkpoint-lookup",
        action="store_true",
        help="Skip Supabase checkpoint lookup (just extract trace data)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=10,
        help="Number of parallel workers for checkpoint lookup (default: 10)",
    )
    parser.add_argument(
        "--modal", action="store_true", help="Run extraction in parallel on Modal"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be processed without actually running (Modal mode)",
    )

    args = parser.parse_args()

    # Validate date arguments
    if args.date:
        start_date = datetime.strptime(args.date, "%Y-%m-%d")
        end_date = start_date
    elif args.start_date:
        if not args.end_date:
            parser.error("--end-date is required with --start-date")
        start_date = datetime.strptime(args.start_date, "%Y-%m-%d")
        end_date = datetime.strptime(args.end_date, "%Y-%m-%d")
    else:
        parser.error("Must provide --date or --start-date")

    # Validate output_path for local mode
    if not args.modal and not args.output_path:
        parser.error("output_path is required for local mode (or use --modal)")

    print("=" * 80)
    print("EXTRACT CONVERSATION INIT FILES")
    print("=" * 80)

    if args.modal:
        # Run on Modal - output goes directly to GCS
        result = run_modal_extraction(
            project_name=args.project,
            start_date=start_date,
            end_date=end_date,
            start_hour=args.start_hour,
            end_hour=args.end_hour,
            skip_checkpoint_lookup=args.skip_checkpoint_lookup,
            dry_run=args.dry_run,
        )

        print("\n" + "=" * 80)
        if result.get("status") == "dry_run":
            print("DRY RUN COMPLETE")
        else:
            print("COMPLETE")
            print(
                f"Output written to GCS: gs://shortcut-training-data/langsmith-traces/trace_conversion/{args.project}/"
            )
        print("=" * 80)

        return 0

    else:
        # Run locally - output to local file
        traces, count = extract_traces_local(
            start_date=start_date,
            end_date=end_date,
            project=args.project,
            start_hour=args.start_hour,
            end_hour=args.end_hour,
            limit=args.limit,
        )

        if count == 0:
            print("\nNo traces found!")
            return 0

        # Lookup checkpoints (unless skipped)
        if not args.skip_checkpoint_lookup:
            traces = lookup_checkpoints(traces, max_workers=args.workers)

        if len(traces) == 0:
            print("\nNo traces to write!")
            return 0

        # Write output
        write_output(
            traces,
            args.output_path,
            include_checkpoints=not args.skip_checkpoint_lookup,
        )

        print("\n" + "=" * 80)
        print("COMPLETE")
        print("=" * 80)

        return 0


if __name__ == "__main__":
    sys.exit(main())
