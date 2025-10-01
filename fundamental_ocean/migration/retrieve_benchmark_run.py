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

from fundamental_ocean.ocean.core.ocean import Ocean
import argparse
import re
import json
from typing import Optional, Dict
from datetime import datetime
from dotenv import load_dotenv
from langsmith import Client
from fundamental_ocean.migration.programmatic_migration_utils.longcut_worker import (
    process_single_task_run,
    Statistics,
)
from fundamental_ocean.migration.programmatic_migration_utils import gcs_benchmark_utils

# Import GCS utilities
from fundamental_ocean.migration.programmatic_migration_utils.gcs_benchmark_utils import (
    find_task_run_folders,
)
from fundamental_ocean.migration.utils.gcs_utils import read_json_from_gcs

# Import LangSmith processing utilities
from fundamental_ocean.migration.langsmith_export.langsmith_utils.batch_processor import (
    fetch_and_process_with_limit,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.file_saver import (
    save_threads_to_files,
)

# Import programmatic verification migration - we'll use a custom version

from fundamental_ocean.config import get_database_url
import psycopg2

load_dotenv()


def extract_run_pattern(run_id: str) -> Optional[str]:
    """
    Extract the run pattern from a full run ID.

    Example:
        "8e4d9a6b_run_20251001_062401_0" -> "run_20251001_062401"

    Args:
        run_id: Full run ID string

    Returns:
        The run pattern (e.g., "run_20251001_062401") or None if not found
    """
    # Match the run pattern, excluding the last _{idx}
    match = re.search(r"(run_\d{8}_\d{6})(?:_\d+)?$", run_id)
    if match:
        return match.group(1)
    return None


def get_benchmark_run_info(
    bucket_name: str, benchmark_id: str
) -> Optional[Dict[str, Optional[str]]]:
    """
    Get the run pattern and timestamp from a benchmark folder by reading one metadata.json.

    Flow:
    1. Look in shortcut_bg_task/benchmark_runs/{benchmark_id}/
    2. Find a task run folder containing metadata.json
    3. Extract run_id from metadata (e.g., "8e4d9a6b_run_20251001_062401_0")
    4. Extract the run pattern (e.g., "run_20251001_062401")
    5. Extract timestamp to narrow search window

    Args:
        bucket_name: GCS bucket name (shortcut_bg_task)
        benchmark_id: Benchmark folder ID (e.g., "benchmark_20251001_172652_9a1d854a")

    Returns:
        Dict with 'run_pattern' and 'timestamp' or None if not found
    """
    benchmark_folder = f"benchmark_runs/{benchmark_id}"

    print(f"🔍 Looking for metadata in {benchmark_folder}")

    # Find task run folders
    run_folders = find_task_run_folders(bucket_name, benchmark_folder)

    if not run_folders:
        print(f"❌ No task run folders found in {benchmark_folder}")
        return None

    # Get the first metadata file
    first_run = run_folders[0]
    print(f"📄 Reading metadata from: {first_run['metadata_path']}")

    # Read full metadata to get both run_id and timestamp

    metadata = read_json_from_gcs(bucket_name, first_run["metadata_path"])
    if not metadata:
        print("❌ Could not read metadata")
        return None

    run_id = metadata.get("run_id")
    if not run_id:
        print("❌ No run_id found in metadata")
        return None

    print(f"📍 Found run_id: {run_id}")

    # Extract run pattern
    run_pattern = extract_run_pattern(run_id)

    if not run_pattern:
        print(f"❌ Could not extract run pattern from: {run_id}")
        return None

    print(f"✅ Extracted run pattern: {run_pattern}")

    # Extract timestamp if available
    timestamp = metadata.get("timestamp")
    if timestamp:
        print(f"🕐 Found timestamp: {timestamp}")

    return {"run_pattern": run_pattern, "timestamp": timestamp}


def retrieve_traces_for_benchmark(
    benchmark_id: str,
    project: str = "longcut-benchmark",
    dry_run: bool = False,
    local: bool = False,
) -> bool:
    """
    Retrieve traces for a benchmark by extracting run pattern and querying LangSmith.

    This function:
    1. Looks in shortcut_bg_task/benchmark_runs/{benchmark_id} for task runs
    2. Reads a metadata.json to get a run_id (e.g., "8e4d9a6b_run_20251001_062401_0")
    3. Extracts the run pattern (e.g., "run_20251001_062401") from the run_id
    4. Uses the timestamp from metadata to search within a 2-hour window
    5. Queries LangSmith for all traces where client_id contains this pattern
    6. Saves matching traces to the fundamental ocean database tables:
       - agent_traces: stores the full LangSmith trace data
       - traces: stores execution metadata with trace_type='user'
    7. Runs programmatic verification migration

    Note: This saves to the fundamental ocean database tables, not the Ocean format.

    Args:
        benchmark_id: Benchmark folder ID (e.g., "benchmark_20251001_172652_9a1d854a")
        project: LangSmith project name
        dry_run: If True, only show what would be done
        local: If True, download traces locally instead of saving to database

    Returns:
        True if successful, False otherwise
    """
    bucket_name = "shortcut_bg_task"  # Always use this bucket

    print(f"🚀 Retrieving traces for benchmark: {benchmark_id}")
    print(f"📦 Using bucket: {bucket_name}")
    print(f"🏷️  LangSmith project: {project}")
    print(f"📍 GCS path: {bucket_name}/benchmark_runs/{benchmark_id}/")

    # Step 0: Check if benchmark_run_id already exists in database (skip if local mode)
    if not local:
        print("\n🔍 Checking if benchmark already exists in database...")

        try:
            # Create Ocean instance
            ocean = Ocean()

            # Build filter
            filter_str = f"t.benchmark_run_id = '{benchmark_id}'"

            # Parse filter condition
            where_clause, having_clause = ocean.db.parse_filter_condition(filter_str)

            # Execute query
            existing_results = ocean.db.query_executions(
                where_clause=where_clause,
                having_clause=having_clause,
                limit=1,  # We just need to know if any exist
                exclude_fields=[],
            )

            if existing_results:
                print(f"\n⚠️  Benchmark '{benchmark_id}' already exists in database!")

                # Show full summary
                all_results = ocean.db.query_executions(
                    where_clause=where_clause,
                    having_clause=having_clause,
                    limit=None,
                    exclude_fields=[],
                )

                print(f"   Found {len(all_results)} execution(s)")
                ocean.db.print_query_summary(
                    "executions", all_results, filter_str, None, []
                )

                print("\n✅ Skipping import - benchmark already exists in database")
                return True

            else:
                print("✅ Benchmark not found in database, proceeding with import...")

        except Exception as e:
            print(f"⚠️  Error checking existing data: {e}")
            # Continue anyway - better to try importing than to fail completely

    # Step 1: Get run info from GCS
    run_info = get_benchmark_run_info(bucket_name, benchmark_id)

    if not run_info or not run_info.get("run_pattern"):
        print(f"❌ Failed to extract run pattern for benchmark: {benchmark_id}")
        return False

    run_pattern = run_info["run_pattern"]
    timestamp_str = run_info.get("timestamp")

    # Step 2: Build metadata filter
    metadata_filter = {"client_id": f"contains:{run_pattern}"}

    print(f"\n📊 Metadata filter: {json.dumps(metadata_filter)}")

    # Step 3: Calculate time window from timestamp
    days_param = None
    if timestamp_str:
        try:
            # Parse timestamp - handle different formats
            if "T" in timestamp_str:
                # ISO format
                timestamp = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
            else:
                # Try common formats
                for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"]:
                    try:
                        timestamp = datetime.strptime(timestamp_str, fmt)
                        break
                    except ValueError:
                        continue
                else:
                    raise ValueError(f"Could not parse timestamp: {timestamp_str}")

            # Calculate hours from timestamp to now
            time_diff = datetime.now() - timestamp.replace(tzinfo=None)
            hours_diff = time_diff.total_seconds() / 3600

            # Add 2-hour buffer (1 hour before, 1 hour after the timestamp)
            days_param = (hours_diff + 2) / 24  # Convert to days for the API

            print(
                f"🕒 Using time window: {days_param:.2f} days from now (includes 2-hour buffer)"
            )
            print(f"   Benchmark timestamp: {timestamp_str}")
            print(
                f"   Search window: ~{hours_diff - 1:.1f} to ~{hours_diff + 1:.1f} hours ago"
            )

        except Exception as e:
            print(f"⚠️  Could not parse timestamp '{timestamp_str}': {e}")
            print("   Falling back to searching all traces (no time filter)")
            days_param = None
    else:
        print("⚠️  No timestamp found in metadata, searching all traces")

    if dry_run:
        print("\n🔍 DRY RUN - Would execute:")
        print(f"   1. Fetch traces from LangSmith with filter: {metadata_filter}")
        if days_param:
            print(f"      Time window: {days_param:.2f} days")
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

    # Step 4: Fetch traces from LangSmith and save to DB
    print("\n📥 Fetching traces from LangSmith...")

    try:
        client = Client()
        threads = fetch_and_process_with_limit(
            client=client,
            project=project,
            days=days_param,  # Use calculated time window
            limit=None,  # No limit, get all matching traces
            metadata_filter=metadata_filter,
            error_threshold=80.0,  # Default error threshold
            save_to_db=not local,  # Save to DB only if not local
        )
        if local:
            save_threads_to_files(threads, project)
        print(f"✅ Successfully fetched and saved {len(threads)} conversation threads")

        # Skip database operations if in local mode
        if local:
            return True

    except Exception as e:
        print(f"❌ Error fetching traces from LangSmith: {e}")
        import traceback

        traceback.print_exc()
        return False

    # Get database connection string once
    connection_string = get_database_url()
    if not connection_string:
        raise ValueError("DATABASE_URL environment variable not set")

    # Create a single database connection for all operations
    conn = psycopg2.connect(connection_string)
    conn.autocommit = False

    try:
        # Step 6: Link GCS benchmark data to traces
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

        # Step 7: Run programmatic verification migration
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

    # Step 8: Run ocean db executions query to show summary
    print("\n📊 Running query to show imported executions summary...")

    try:
        # Create Ocean instance
        ocean = Ocean()
        # Build filter
        filter_str = f"t.benchmark_run_id = '{benchmark_id}'"

        # Parse filter condition
        where_clause, having_clause = ocean.db.parse_filter_condition(filter_str)

        # Execute query
        results = ocean.db.query_executions(
            where_clause=where_clause,
            having_clause=having_clause,
            limit=None,
            exclude_fields=[],
        )

        # Print summary
        ocean.db.print_query_summary("executions", results, filter_str, None, [])

    except Exception as e:
        print(f"⚠️  Error running query summary: {e}")
        import traceback

        traceback.print_exc()

    return True


def migrate_programmatic_scores_for_benchmark(
    conn,
    benchmark_run_id: str,
    dry_run: bool = False,
) -> Dict[str, int]:
    """
    Migrate programmatic scores for a specific benchmark_run_id.
    This is a modified version of the main migration function that filters by benchmark_run_id.
    """
    from psycopg2.extras import RealDictCursor
    from fundamental_ocean.migration.programmatic_verification_migration import (
        find_trace_for_score,
        convert_datetime_to_iso,
    )

    stats = {
        "total": 0,
        "migrated": 0,
        "trace_not_found": 0,
        "already_exists": 0,
        "errors": 0,
    }

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        # Check if benchmark_programmatic_scores table exists
        cur.execute("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_name = 'benchmark_programmatic_scores'
            )
        """)

        if not cur.fetchone()["exists"]:
            print("❌ Table 'benchmark_programmatic_scores' does not exist!")
            return stats

        # Get scores for this specific benchmark_run_id
        query = """
            SELECT *
            FROM benchmark_programmatic_scores
            WHERE run_id = %s
            ORDER BY created_at
        """

        cur.execute(query, (benchmark_run_id,))
        scores = cur.fetchall()

        print(
            f"📊 Found {len(scores)} programmatic scores for benchmark_run_id: {benchmark_run_id}"
        )

        for score in scores:
            stats["total"] += 1

            # Find the trace for this score
            trace_result = find_trace_for_score(
                conn,
                score["run_id"],
                score["original_task_id"],
            )

            if not trace_result:
                print(
                    f"  ❌ No trace found for: {score['run_id']}/{score['original_task_id']}"
                )
                stats["trace_not_found"] += 1
                continue

            trace, trial_from_trace = trace_result

            # Determine trial number
            trial_num = score.get("trial_number", 0)

            # Create verification_id
            verification_id = f"programmatic-verification-{score['id']}"

            if dry_run:
                print(f"  🔸 DRY-RUN: Would migrate score for {trace['trace_id']}")
                continue

            try:
                # Check if already exists
                cur.execute(
                    """
                    SELECT 1 FROM verification_results
                    WHERE trace_id = %s AND verification_id = %s AND type = 'programmatic'
                """,
                    (trace["trace_id"], verification_id),
                )

                if cur.fetchone():
                    print(f"  ⏭️  Already exists: {trace['trace_id']}/{verification_id}")
                    stats["already_exists"] += 1
                    continue

                # Build metadata
                metadata = {}
                if score.get("metadata"):
                    if isinstance(score["metadata"], dict):
                        metadata.update(convert_datetime_to_iso(score["metadata"]))
                    else:
                        metadata["original_metadata"] = convert_datetime_to_iso(
                            score["metadata"]
                        )

                # Add migration info
                metadata["migrated_from"] = "benchmark_programmatic_scores"
                metadata["migration_date"] = datetime.now().isoformat()
                metadata["trial_number"] = trial_num

                # Insert into verification_results
                cur.execute(
                    """
                    INSERT INTO verification_results (
                        verification_id,
                        trace_id,
                        task_id,
                        benchmark_run_id,
                        type,
                        score,
                        metadata,
                        created_at
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s::jsonb, %s
                    )
                """,
                    (
                        verification_id,
                        trace["trace_id"],
                        score["original_task_id"],
                        score["run_id"],
                        "programmatic",
                        score["score"],
                        json.dumps(metadata) if metadata else None,
                        score.get("created_at"),
                    ),
                )

                # Update verification_ids array in traces table
                current_ids = trace["verification_ids"] or []
                if verification_id not in current_ids:
                    current_ids.append(verification_id)

                cur.execute(
                    """
                    UPDATE traces 
                    SET verification_ids = %s
                    WHERE id = %s
                """,
                    (current_ids, trace["trace_id"]),
                )

                print(
                    f"  ✅ Migrated: {trace['trace_id']}/{verification_id} (score: {score['score']})"
                )
                stats["migrated"] += 1

                # Commit after each verification
                conn.commit()

            except Exception as e:
                print(f"  ❌ Error migrating score: {e}")
                stats["errors"] += 1
                conn.rollback()
                continue

    # Final commit
    if not dry_run:
        conn.commit()

    return stats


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
