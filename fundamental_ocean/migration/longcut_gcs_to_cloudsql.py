#!/usr/bin/env python3
"""
Link GCS benchmark runs to existing LangSmith traces in PostgreSQL.

This script:
1. Scans GCS for benchmark runs with run_id in metadata.json
2. Matches run_id to agent_trace.langgraph_trace.metadata.client_id in PostgreSQL
3. Updates the traces to be source=benchmark and adds verification results
4. Inserts verifier traces and verification results

Usage:
    uv run python fundamental_ocean/migration/longcut_gcs_to_cloudsql.py
    uv run python fundamental_ocean/migration/longcut_gcs_to_cloudsql.py --dry-run --limit 5
    uv run python fundamental_ocean/migration/longcut_gcs_to_cloudsql.py --hours 24  # Process last 24 hours
    uv run python fundamental_ocean/migration/longcut_gcs_to_cloudsql.py --dry-run --hours 48 --limit 10
"""

import argparse
import psycopg2
from datetime import datetime, timedelta
import re
from fundamental_ocean.cli.config import get_database_url, get_gcs_bucket
from fundamental_ocean.models.models import AgentTrace
from fundamental_ocean.migration.verification_migration import (
    gcs_benchmark_utils,
    db_utils,
)


def process_verification_results(
    conn, verification_results, trace_id, benchmark_run_id, dry_run=False
):
    """Process and insert verification results."""
    verification_ids = []

    for vr in verification_results:
        # Create verifier AgentTrace
        verifier_trace = AgentTrace()
        verifier_trace.agent_name = "verifier"
        verifier_trace.trace_id = f"{vr['verification_id']}_verifier"
        verifier_trace.message_history = vr["conversation_parts"]
        verifier_trace.model = "claude-sonnet-4-20250514"  # Standard verifier model

        if dry_run:
            print(f"       - Would insert verifier trace: {verifier_trace.trace_id}")
            verification_ids.append(vr["verification_id"])
        else:
            # Insert verifier trace
            verifier_trace_uuid = db_utils.insert_verifier_trace(conn, verifier_trace)

            # Insert verification result
            db_utils.insert_verification_result(
                conn, vr, trace_id, benchmark_run_id, verifier_trace_uuid
            )

            verification_ids.append(vr["verification_id"])

    return verification_ids


def process_single_task_run(conn, bucket_name, benchmark_id, run_info, dry_run=False):
    """Process a single task run, checking if it exists in PostgreSQL."""
    # Get run_id from metadata
    run_id = gcs_benchmark_utils.get_run_id_from_metadata(
        bucket_name, run_info["metadata_path"]
    )
    print(f"      🔍 Run ID: {run_id}")

    if not run_id:
        return None, "no_run_id"

    print(f"    🔍 Checking run_id: {run_id}")

    # Check if trace exists in PostgreSQL
    trace = db_utils.find_trace_by_client_id(conn, run_id)

    if not trace:
        print("      ❌ No trace found in PostgreSQL")
        return None, "not_found"

    print(f"      ✅ Found trace: {trace['trace_id']}")

    # Check if already a benchmark
    if trace["source"] == "benchmark":
        print("      ⏭️  Already marked as benchmark, skipping")
        return None, "already_benchmark"

    # Extract task_id from metadata or use task_name
    task_id = run_info["task_name"]  # Default to task_name

    # Get verification results
    verification_results = gcs_benchmark_utils.extract_verification_results_for_folder(
        bucket_name, run_info["folder"], task_id, run_id
    )

    print(f"      📊 Found {len(verification_results)} verification results")

    if dry_run:
        print(f"      🔸 DRY-RUN: Would update trace {trace['trace_id']}")
        print(f"         - task_id: {task_id}")
        print(f"         - benchmark_run_id: {benchmark_id}")
        print(f"         - verification_count: {len(verification_results)}")
        return trace, "dry_run"

    try:
        # Process verification results
        verification_ids = process_verification_results(
            conn, verification_results, trace["trace_id"], benchmark_id, dry_run
        )

        # Update the trace to be a benchmark trace
        db_utils.update_trace_as_benchmark(
            conn, trace["trace_id"], task_id, benchmark_id, verification_ids
        )

        conn.commit()
        print("      ✅ Successfully linked as benchmark trace")
        return trace, "success"

    except Exception as e:
        conn.rollback()
        print(f"      ❌ Error updating trace: {e}")
        return None, "error"


def link_all_benchmarks_efficient(
    conn, bucket_name, limit=None, dry_run=False, hours=None
):
    """Efficiently link benchmarks by only reading metadata when needed.

    Args:
        conn: Database connection
        bucket_name: GCS bucket name
        limit: Limit number of benchmark runs to process
        dry_run: Run without making database changes
        hours: Only process benchmarks from the last N hours
    """
    # Get benchmark folders (just names, no metadata)
    benchmark_folders = gcs_benchmark_utils.list_benchmark_folders(bucket_name)

    # Filter by time if hours is specified
    if hours is not None:
        cutoff_time = datetime.now() - timedelta(hours=hours)
        filtered_folders = []

        for folder in benchmark_folders:
            # Extract timestamp from folder name (format: id_longcut_YYYYMMDD_HHMMSS)
            match = re.search(r"_([0-9]{8})_([0-9]{6})/?$", folder)
            if match:
                date_str = match.group(1)
                time_str = match.group(2)

                # Parse the timestamp
                try:
                    folder_time = datetime.strptime(
                        f"{date_str}_{time_str}", "%Y%m%d_%H%M%S"
                    )
                    if folder_time >= cutoff_time:
                        filtered_folders.append(folder)
                except ValueError:
                    print(f"⚠️  Could not parse timestamp from folder: {folder}")
                    continue
            else:
                print(f"⚠️  No timestamp found in folder name: {folder}")

        print(f"🕐 Filtering to benchmarks from the last {hours} hours")
        print(f"   Cutoff time: {cutoff_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"   Found {len(filtered_folders)} benchmarks after {cutoff_time}")
        benchmark_folders = filtered_folders

    if limit:
        print(f"🔢 Limiting to first {limit} benchmark runs")
        benchmark_folders = benchmark_folders[:limit]

    stats = {
        "linked": 0,
        "not_found": 0,
        "already_benchmark": 0,
        "no_run_id": 0,
        "errors": 0,
        "total_runs_checked": 0,
    }

    print(f"\n🔗 Processing {len(benchmark_folders)} benchmark folders...")

    for i, benchmark_folder in enumerate(benchmark_folders):
        benchmark_id = benchmark_folder.split("/")[-1]
        print(f"\n[{i + 1}/{len(benchmark_folders)}] 📁 Processing: {benchmark_id}")

        # Find task run folders (without reading metadata yet)
        run_folders = gcs_benchmark_utils.find_task_run_folders(
            bucket_name, benchmark_folder
        )

        if not run_folders:
            print("  ⚠️  No task runs found")
            continue

        print(f"  📋 Found {len(run_folders)} task runs to check")

        # Process each run
        for j, run_info in enumerate(run_folders):
            print(
                f"  [{j + 1}/{len(run_folders)}] {run_info['task_name']}/{run_info['run_folder_name']}"
            )
            stats["total_runs_checked"] += 1

            trace, status = process_single_task_run(
                conn, bucket_name, benchmark_id, run_info, dry_run
            )

            # Update statistics
            if status == "success" or status == "dry_run":
                stats["linked"] += 1
            elif status == "not_found":
                stats["not_found"] += 1
            elif status == "already_benchmark":
                stats["already_benchmark"] += 1
            elif status == "no_run_id":
                stats["no_run_id"] += 1
            elif status == "error":
                stats["errors"] += 1

    # Print summary
    print("\n🎉 Linking complete!")
    print(f"📊 Total runs checked: {stats['total_runs_checked']}")
    print(f"✅ Successfully linked: {stats['linked']}")
    print(f"⏭️  Already benchmarks: {stats['already_benchmark']}")
    print(f"❌ Traces not found: {stats['not_found']}")
    print(f"⚠️  No run_id in metadata: {stats['no_run_id']}")
    print(f"❌ Errors: {stats['errors']}")


def main():
    """Main function."""
    print("🚀 Starting link_gcs_benchmarks_to_langsmith script")

    parser = argparse.ArgumentParser(
        description="Link GCS benchmark runs to PostgreSQL traces"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run in dry-run mode (no database updates)",
    )
    parser.add_argument(
        "--limit", type=int, help="Limit number of benchmarks to process"
    )
    parser.add_argument(
        "--hours", type=int, help="Only process benchmarks from the last N hours"
    )
    args = parser.parse_args()

    print("📋 Getting configuration...")
    connection_string = get_database_url()
    bucket_name = get_gcs_bucket()

    if connection_string:
        print("✅ Database URL configured")
    else:
        print("❌ Database URL missing")

    if bucket_name:
        print(f"✅ GCS bucket configured: {bucket_name}")
    else:
        print("❌ GCS bucket missing")

    if not connection_string or not bucket_name:
        raise ValueError("Missing required environment variables")

    if args.dry_run:
        print("🔍 Running in DRY-RUN mode - no database changes will be made")

    # Connect to database
    conn = None
    try:
        print("🔌 Connecting to CloudSQL...")
        conn = psycopg2.connect(connection_string)
        conn.autocommit = False
        print("✅ Connected to CloudSQL")

        # Run the efficient linking process
        print("🔗 Starting efficient benchmark linking process...")
        link_all_benchmarks_efficient(
            conn, bucket_name, args.limit, args.dry_run, args.hours
        )

    except Exception as e:
        print(f"❌ Linking failed: {e}")
        import traceback

        traceback.print_exc()
        raise
    finally:
        if conn:
            conn.close()
            print("Disconnected from CloudSQL")


if __name__ == "__main__":
    main()
