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
from typing import Optional
from psycopg2 import pool
from concurrent.futures import ThreadPoolExecutor, as_completed

from fundamental_ocean.config import get_database_url, get_gcs_bucket
from fundamental_ocean.migration.programmatic_migration_utils import gcs_benchmark_utils
from fundamental_ocean.migration.programmatic_migration_utils.longcut_worker import (
    Statistics,
    process_benchmark_folder,
)


def link_gcs_benchmarks_to_traces(
    connection_string: str,
    bucket_name: str,
    limit: Optional[int] = None,
    hours: Optional[int] = None,
    dry_run: bool = False,
    max_workers: int = 5,
    verbose: bool = False,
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
                        # Show progress with detailed breakdown
                        benchmark_id = benchmark_folder.split("/")[-1]
                        summary = result.get("summary", "processed")
                        tasks = result.get("processed", 0)
                        task_time = result.get("total_time", 0)

                        print(
                            f"[{completed}/{len(benchmark_folders)}] {benchmark_id}: "
                            f"{tasks} tasks ({summary}) "
                            f"[{task_time:.1f}s] - Rate: {rate:.1f} benchmarks/sec"
                        )
                except Exception as e:
                    print(
                        f"[{completed}/{len(benchmark_folders)}] ❌ {benchmark_folder.split('/')[-1]}: {e}"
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
