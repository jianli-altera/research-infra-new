#!/usr/bin/env python3
"""
Retrieve traces from a benchmark ID by extracting run pattern from GCS metadata.

This script:
1. Takes a benchmark ID (e.g., benchmark_20251001_172652_9a1d854a)
2. Looks in shortcut_bg_task/benchmark_runs/{benchmark_id} for task run folders
3. Reads a metadata.json file to get a run_id (e.g., 8e4d9a6b_run_20251001_062401_0)
4. Extracts the run pattern (e.g., run_20251001_062401) from the run_id
5. Extracts timestamp from metadata to narrow the search window
6. Uses that pattern to query LangSmith for all traces with matching client_id
7. Saves matching traces to the database
8. Links GCS benchmark data to the imported traces (updates source to 'benchmark')
9. Runs programmatic verification migration for that benchmark_run_id
10. Shows a summary of imported executions using ocean db command

The traces are saved to the fundamental ocean database tables:
- agent_traces: stores the full LangSmith trace data including message history
- traces: stores execution metadata with trace_type='user'

Note: This does NOT convert traces to Ocean format - it saves them to the
fundamental ocean database for later processing.

Usage:
    # Import to database:
    uv run python fundamental_ocean/migration/retrieve_benchmark_run.py --benchmark-id benchmark_20251001_172652_9a1d854a

    # Download locally only:
    uv run python fundamental_ocean/migration/retrieve_benchmark_run.py --benchmark-id benchmark_20251001_172652_9a1d854a --local

    # Dry run:
    uv run python fundamental_ocean/migration/retrieve_benchmark_run.py --benchmark-id benchmark_20251001_172652_9a1d854a --dry-run

    # Different project:
    uv run python fundamental_ocean/migration/retrieve_benchmark_run.py --benchmark-id benchmark_20251001_172652_9a1d854a --project longcut
"""

from fundamental_ocean.core.ocean import Ocean
import argparse
from dotenv import load_dotenv  # type: ignore
from fundamental_ocean.migration.programmatic_migration_utils.longcut_worker import (
    process_single_task_run,
    Statistics,
)
from fundamental_ocean.migration.programmatic_migration_utils import gcs_benchmark_utils

# Import utilities from the new files
from fundamental_ocean.migration.utils.benchmark_utils import (
    get_benchmark_run_info,
    check_benchmark_exists,
    show_benchmark_summary,
)
from fundamental_ocean.migration.utils.langsmith_utils import (
    fetch_traces_from_langsmith,
    parse_time_window,
)
from fundamental_ocean.migration.utils.programmatic_verification_utils import (
    migrate_programmatic_scores_for_benchmark,
)
from fundamental_ocean.migration.utils.gcs_benchmark_utils import (
    retrieve_shortcut_benchmark_from_gcs,
)
from fundamental_ocean.migration.shortcut_gcs_to_cloudsql import GCSToCloudSQLMigrator

from fundamental_ocean.config import get_database_url
import psycopg2
import sys

load_dotenv()


def retrieve_traces_for_benchmark(
    benchmark_id: str,
    project: str = "longcut-benchmark",
    dry_run: bool = False,
    local: bool = False,
) -> bool:
    """
    Retrieve traces for a benchmark. The retrieval method depends on the benchmark type:

    - Longcut benchmarks (contains "longcut" in ID): Uses LangSmith API
    - Shortcut benchmarks: Reads directly from GCS

    This function:
    1. Detects benchmark type from the benchmark_id
    2. For Longcut benchmarks:
       - Extracts run pattern from GCS metadata
       - Queries LangSmith for traces with matching client_id
       - Saves traces to database
    3. For Shortcut benchmarks:
       - Reads traces directly from GCS bucket
       - Saves traces to database
    4. Links GCS benchmark data to imported traces
    5. Runs programmatic verification migration

    Args:
        benchmark_id: Benchmark folder ID (e.g., "benchmark_20251001_172652_9a1d854a")
        project: LangSmith project name (only used for longcut benchmarks)
        dry_run: If True, only show what would be done
        local: If True, download traces locally instead of saving to database

    Returns:
        True if successful, False otherwise
    """
    bucket_name = "shortcut_bg_task"  # Always use this bucket

    # Detect benchmark type
    is_longcut = "longcut" in benchmark_id.lower()
    benchmark_type = "longcut" if is_longcut else "shortcut"
    print(f"benchmark_type: {benchmark_type}, is_longcut: {is_longcut}")

    print(f"🚀 Retrieving traces for {benchmark_type} benchmark: {benchmark_id}")
    print(f"📦 Using bucket: {bucket_name}")
    if is_longcut:
        print(f"🏷️  LangSmith project: {project}")
    print(f"📍 GCS path: {bucket_name}/benchmark_runs/{benchmark_id}/")

    # Step 0: Check if benchmark_run_id already exists in database (skip if local mode)
    if not local:
        ocean = Ocean()
        if check_benchmark_exists(ocean, benchmark_id):
            return True

    # Handle different flows based on benchmark type
    if is_longcut:
        # LONGCUT FLOW: Use LangSmith API
        return retrieve_longcut_benchmark(
            bucket_name, benchmark_id, project, dry_run, local
        )
    else:
        # SHORTCUT FLOW: Read directly from GCS
        return retrieve_shortcut_benchmark(bucket_name, benchmark_id, dry_run, local)


def retrieve_longcut_benchmark(
    bucket_name: str, benchmark_id: str, project: str, dry_run: bool, local: bool
) -> bool:
    """Retrieve longcut benchmark using LangSmith API."""
    # Step 1: Get run info from GCS
    run_info = get_benchmark_run_info(bucket_name, benchmark_id)

    if not run_info or not run_info.get("run_pattern"):
        print(f"❌ Failed to extract run pattern for benchmark: {benchmark_id}")
        return False

    run_pattern: str = run_info["run_pattern"]
    timestamp_str = run_info.get("timestamp")

    # Calculate end time automatically - add 2 hours to the start timestamp
    # This covers most benchmark runs with some buffer
    end_time_str = None
    if timestamp_str:
        try:
            from datetime import datetime, timedelta

            if "T" in timestamp_str:
                start_time = datetime.fromisoformat(
                    timestamp_str.replace("Z", "+00:00")
                )
            else:
                start_time = datetime.fromisoformat(timestamp_str)
            end_time = start_time + timedelta(hours=2)
            end_time_str = end_time.isoformat()
            print(f"📅 Auto-calculated end time: {end_time_str} (start + 2 hours)")
        except Exception as e:
            print(f"⚠️  Could not calculate end time: {e}")

    # Step 2: Handle dry run
    if dry_run:
        print("\n🔍 DRY RUN - Would execute:")
        print(f"   1. Fetch traces from LangSmith with run pattern: {run_pattern}")
        if timestamp_str:
            print(f"      Using timestamp: {timestamp_str}")
        if local:
            print("   2. Save traces to local files")
        else:
            print("   2. Save traces to database")
            print("   3. Link GCS benchmark data to traces")
            print(
                f"   4. Run programmatic verification migration for benchmark_run_id: {benchmark_id}"
            )
            print("   5. Show summary of imported executions")
        return True

    # Step 3: Parse time window
    time_window = parse_time_window(timestamp_str, end_time_str)
    start_time = time_window["start_time"] if time_window else None
    end_time = time_window["end_time"] if time_window else None

    # Step 4: Fetch traces from LangSmith
    try:
        threads = fetch_traces_from_langsmith(
            run_pattern=run_pattern,
            start_time=start_time,
            end_time=end_time,
            project=project,
            save_to_db=not local,
            local_save=local,
        )

    except Exception as e:
        print(f"❌ Error fetching traces from LangSmith: {e}")
        return False

    # Continue with database operations for longcut
    return finalize_benchmark_import(bucket_name, benchmark_id, dry_run)


def retrieve_shortcut_benchmark(
    bucket_name: str, benchmark_id: str, dry_run: bool, local: bool
) -> bool:
    """Retrieve shortcut benchmark directly from GCS."""
    # Handle dry run
    if dry_run:
        print("\n🔍 DRY RUN - Would execute:")
        print("   1. Read traces directly from GCS")
        print("   2. Save traces to database")
        print(
            f"   3. Run programmatic verification migration for benchmark_run_id: {benchmark_id}"
        )
        print("   4. Show summary of imported executions")
        return True

    # Get database connection
    connection_string = get_database_url()
    if not connection_string:
        raise ValueError("DATABASE_URL environment variable not set")

    conn = psycopg2.connect(connection_string)
    conn.autocommit = False

    try:
        # Import traces from GCS
        print("\n📥 Importing traces from GCS...")

        # Check if a timeframe was provided for test mode
        timeframe_days = None
        if len(sys.argv) > 2:
            try:
                timeframe_days = int(sys.argv[2])
                print(f"Test mode with timeframe: {timeframe_days} days")
            except ValueError:
                print("Invalid timeframe value, proceeding without timeframe filter")

        migrator = GCSToCloudSQLMigrator(
            connection_string or "",
            bucket_name or "shortcut-bg-task",
            timeframe_days,
        )
        try:
            migrator.connect_db()
            migrator.setup_schema()

            test_folder = f"task/{benchmark_id}"
            migrator.migrate_task_to_cloudsql(test_folder)

        finally:
            migrator.disconnect_db()

        return finalize_benchmark_import(bucket_name, benchmark_id, dry_run)

    except Exception as e:
        print(f"❌ Error during processing: {e}")
        import traceback

        traceback.print_exc()
        conn.rollback()
        return False

    finally:
        conn.close()

    if local:
        print(
            f"""To download the benchmark run:
ocean db executions --filter "t.benchmark_run_id = '{benchmark_id}'" --format json > {benchmark_id}.json
"""
        )

    print(f"\n✅ Successfully retrieved all data for benchmark: {benchmark_id}")

    # Show summary
    ocean = Ocean()
    show_benchmark_summary(ocean, benchmark_id)

    return True


def finalize_benchmark_import(
    bucket_name: str, benchmark_id: str, dry_run: bool
) -> bool:
    """Finalize benchmark import with GCS linking and programmatic verification."""
    # Get database connection string once
    connection_string = get_database_url()
    if not connection_string:
        raise ValueError("DATABASE_URL environment variable not set")

    # Create a single database connection for all operations
    conn = psycopg2.connect(connection_string)
    conn.autocommit = False

    try:
        # Step 4: Link GCS benchmark data to traces
        print("\n🔗 Linking GCS benchmark data to imported traces...")

        try:
            # Create statistics object
            stats = Statistics()

            # Find task run folders for this benchmark
            benchmark_folder = f"benchmark_runs/{benchmark_id}"
            run_folders = gcs_benchmark_utils.find_task_run_folders(
                bucket_name, benchmark_folder
            )

            if run_folders:
                print(f"📁 Found {len(run_folders)} task runs to link")

                linked = 0
                for run_info in run_folders:
                    trace, status = process_single_task_run(
                        conn=conn,
                        bucket_name=bucket_name,
                        benchmark_id=benchmark_id,
                        run_info=run_info,
                        dry_run=dry_run,
                        verbose=True,
                    )
                    if status == "success":
                        linked += 1

                print(
                    f"✅ GCS linking complete: linked {linked}/{len(run_folders)} task runs"
                )
            else:
                print("⚠️  No task runs found to link")

        except Exception as e:
            print(f"⚠️  Error linking GCS data: {e}")
            # This is non-critical - traces are imported, just missing GCS links
            import traceback

            traceback.print_exc()

        # Step 5: Run programmatic verification migration
        print("\n🔄 Running programmatic verification migration...")

        # Run migration for this specific benchmark_run_id
        stats = migrate_programmatic_scores_for_benchmark(
            conn=conn, benchmark_run_id=benchmark_id, dry_run=False
        )

        print("✅ Programmatic verification migration complete:")
        print(f"   - Total records: {stats['total']}")
        print(f"   - Migrated: {stats['migrated']}")
        print(f"   - Already exists: {stats['already_exists']}")
        print(f"   - Errors: {stats['errors']}")

    except Exception as e:
        print(f"❌ Error during processing: {e}")
        import traceback

        traceback.print_exc()
        conn.rollback()
        return False

    finally:
        # Always close the connection
        conn.close()

    print(f"\n✅ Successfully retrieved all data for benchmark: {benchmark_id}")

    # Step 6: Show summary
    ocean = Ocean()
    show_benchmark_summary(ocean, benchmark_id)

    return True


def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(
        description="Retrieve traces from a benchmark ID by extracting run pattern from GCS"
    )
    parser.add_argument(
        "--benchmark-id",
        required=True,
        help="Benchmark ID (folder name in GCS, e.g., 'benchmark_20251001_172652_9a1d854a')",
    )
    parser.add_argument(
        "--project",
        default="longcut-benchmark",
        help="LangSmith project name (default: longcut-benchmark)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without making changes",
    )
    parser.add_argument(
        "--local",
        action="store_true",
        help="Download traces locally in addition to saving to database",
    )

    args = parser.parse_args()

    # Run the retrieval
    success = retrieve_traces_for_benchmark(
        benchmark_id=args.benchmark_id,
        project=args.project,
        dry_run=args.dry_run,
        local=args.local,
    )

    if not success:
        exit(1)


if __name__ == "__main__":
    main()
