#!/usr/bin/env python3
"""
Link GCS benchmark runs to existing LangSmith traces in PostgreSQL.

This script:
1. Scans GCS for benchmark runs with run_id in metadata.json
2. Matches run_id to agent_trace.langgraph_trace.metadata.client_id in PostgreSQL
3. Updates the traces to be source=benchmark and adds verification results
4. Inserts verifier traces and verification results

Uses ThreadPoolExecutor for concurrent processing of benchmarks.

Usage:
    uv run python fundamental_ocean/migration/longcut_gcs_to_cloudsql.py
    uv run python fundamental_ocean/migration/longcut_gcs_to_cloudsql.py --dry-run --limit 5 --workers 10
"""

import time
import argparse
from psycopg2 import pool
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
from fundamental_ocean.config import get_database_url, get_gcs_bucket
from fundamental_ocean.models.models import AgentTrace
from fundamental_ocean.migration.programmatic_migration_utils import (
    gcs_benchmark_utils,
    db_utils,
)


class Statistics:
    """Thread-safe statistics tracker."""

    def __init__(self):
        self.lock = Lock()
        self.stats = {
            "linked": 0,
            "not_found": 0,
            "already_benchmark": 0,
            "no_run_id": 0,
            "errors": 0,
            "total_runs_checked": 0,
        }

    def increment(self, key, value=1):
        with self.lock:
            self.stats[key] += value

    def get_stats(self):
        with self.lock:
            return self.stats.copy()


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


def process_single_task_run(
    conn, bucket_name, benchmark_id, run_info, dry_run=False, verbose=False
):
    """Process a single task run, checking if it exists in PostgreSQL."""
    # Get run_id from metadata
    run_id = gcs_benchmark_utils.get_run_id_from_metadata(
        bucket_name, run_info["metadata_path"]
    )

    if not run_id:
        return None, "no_run_id"

    # Check if trace exists in PostgreSQL
    trace = db_utils.find_trace_by_client_id(conn, run_id)

    if not trace:
        if verbose:
            print(f"      ❌ No trace found for run_id: {run_id}")
        return None, "not_found"

    # Check if already a benchmark
    if trace["source"] == "benchmark":
        if verbose:
            print(f"      ⏭️  Already benchmark: {trace['trace_id']}")
        return None, "already_benchmark"

    # Extract task_id from metadata or use task_name
    task_id = run_info["task_name"]  # Default to task_name

    # Get verification results
    verification_results = gcs_benchmark_utils.extract_verification_results_for_folder(
        bucket_name, run_info["folder"], task_id, run_id
    )

    if dry_run:
        if verbose:
            print(
                f"      🔸 DRY-RUN: Would update trace {trace['trace_id']} with {len(verification_results)} verifications"
            )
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
        if verbose:
            print(f"      ✅ Linked trace: {trace['trace_id']}")
        return trace, "success"

    except Exception as e:
        conn.rollback()
        if verbose:
            print(f"      ❌ Error updating trace: {e}")
        return None, "error"


def process_benchmark_folder(
    benchmark_folder, bucket_name, connection_pool, dry_run, stats, verbose=False
):
    """
    Process a single benchmark folder. This function will be executed in parallel.
    Each worker gets a connection from the pool.
    """

    benchmark_id = benchmark_folder.split("/")[-1]
    local_stats = {"processed": 0, "linked": 0}
    timings = {}

    # Get a connection from the pool
    conn = None
    try:
        t0 = time.time()
        conn = connection_pool.getconn()
        conn.autocommit = False
        timings["db_connect"] = time.time() - t0

        # Find task run folders
        t1 = time.time()
        run_folders = gcs_benchmark_utils.find_task_run_folders(
            bucket_name, benchmark_folder
        )
        timings["gcs_list"] = time.time() - t1

        if not run_folders:
            if verbose:
                timing_str = ", ".join(f"{k}={v:.2f}s" for k, v in timings.items())
                print(f"📁 {benchmark_id}: No task runs found ({timing_str})")
            return local_stats

        if verbose:
            print(f"📁 {benchmark_id}: Processing {len(run_folders)} task runs")

        # Process each run sequentially within this benchmark
        for run_info in run_folders:
            stats.increment("total_runs_checked")
            local_stats["processed"] += 1

            trace, status = process_single_task_run(
                conn, bucket_name, benchmark_id, run_info, dry_run, verbose=verbose
            )

            # Update global statistics
            if status == "success" or status == "dry_run":
                stats.increment("linked")
                local_stats["linked"] += 1
            elif status == "not_found":
                stats.increment("not_found")
            elif status == "already_benchmark":
                stats.increment("already_benchmark")
            elif status == "no_run_id":
                stats.increment("no_run_id")
            elif status == "error":
                stats.increment("errors")

        if verbose:
            print(
                f"✅ {benchmark_id}: Completed {local_stats['processed']} runs, linked {local_stats['linked']}"
            )

    except Exception as e:
        print(f"❌ Error processing benchmark {benchmark_id}: {e}")
        import traceback

        traceback.print_exc()
    finally:
        if conn:
            connection_pool.putconn(conn)

    return local_stats


def link_gcs_benchmarks_to_traces(
    connection_string,
    bucket_name,
    limit=None,
    hours=None,
    dry_run=False,
    max_workers=5,
    verbose=False,
):
    """
    Efficiently link benchmarks by parallelizing benchmark processing.

    Args:
        connection_string: PostgreSQL connection string
        bucket_name: GCS bucket name
        limit: Limit number of benchmark folders to process
        hours: Only process benchmarks modified in last N hours
        dry_run: If True, don't make database changes
        max_workers: Number of parallel workers (default: 5)
        verbose: Print detailed progress information
    """

    # Get benchmark folders
    benchmark_folders = gcs_benchmark_utils.list_benchmark_folders(
        bucket_name, hours=hours
    )

    if limit:
        print(f"🔢 Limiting to first {limit} benchmark runs")
        benchmark_folders = benchmark_folders[:limit]

    stats = Statistics()

    print(
        f"\n🚀 Processing {len(benchmark_folders)} benchmark folders with {max_workers} parallel workers..."
    )
    start_time = time.time()

    # Create a connection pool for efficient DB connection reuse
    print(f"🔗 Creating connection pool with {max_workers} connections...")
    connection_pool = pool.ThreadedConnectionPool(
        minconn=1, maxconn=max_workers, dsn=connection_string
    )

    try:
        # Process benchmarks in parallel
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all benchmark processing jobs
            future_to_benchmark = {
                executor.submit(
                    process_benchmark_folder,
                    folder,
                    bucket_name,
                    connection_pool,
                    dry_run,
                    stats,
                    verbose,
                ): folder
                for folder in benchmark_folders
            }

            print(f"📤 Submitted {len(future_to_benchmark)} jobs to thread pool")

            # Process completed futures
            completed = 0
            for future in as_completed(future_to_benchmark):
                benchmark_folder = future_to_benchmark[future]
                completed += 1
                elapsed = time.time() - start_time
                rate = completed / elapsed if elapsed > 0 else 0

                try:
                    result = future.result()
                    if not verbose:
                        # Show progress with rate information
                        print(
                            f"[{completed}/{len(benchmark_folders)}] ✅ {benchmark_folder.split('/')[-1]}: "
                            f"{result['processed']} processed, {result['linked']} linked "
                            f"({rate:.1f} benchmarks/sec, {elapsed:.1f}s elapsed)"
                        )
                except Exception as e:
                    print(
                        f"[{completed}/{len(benchmark_folders)}] ❌ {benchmark_folder}: {e}"
                    )
    finally:
        # Close the connection pool
        print("🔌 Closing connection pool...")
        connection_pool.closeall()

    # Print summary
    final_stats = stats.get_stats()
    print("\n🎉 Linking complete!")
    print(f"📊 Total runs checked: {final_stats['total_runs_checked']}")
    print(f"✅ Successfully linked: {final_stats['linked']}")
    print(f"⏭️  Already benchmarks: {final_stats['already_benchmark']}")
    print(f"❌ Traces not found: {final_stats['not_found']}")
    print(f"⚠️  No run_id in metadata: {final_stats['no_run_id']}")
    print(f"❌ Errors: {final_stats['errors']}")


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
        "--hours",
        type=int,
        help="Only process benchmarks modified in the last N hours",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=30,
        help="Number of parallel workers (default: 5)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print detailed progress information",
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

    print(f"⚙️  Using {args.workers} parallel workers")

    # Run the parallel linking process
    try:
        link_gcs_benchmarks_to_traces(
            connection_string,
            bucket_name,
            limit=args.limit,
            hours=args.hours,
            dry_run=args.dry_run,
            max_workers=args.workers,
            verbose=args.verbose,
        )
    except Exception as e:
        print(f"❌ Linking failed: {e}")
        import traceback

        traceback.print_exc()
        raise


if __name__ == "__main__":
    main()
