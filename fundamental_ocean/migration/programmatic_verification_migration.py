#!/usr/bin/env python3
"""
Migrate benchmark_programmatic_scores table to verification_results table.

This script:
1. Reads from benchmark_programmatic_scores table
2. Maps each score to the corresponding agent execution in traces table
3. Inserts the scores into verification_results table with proper linking
4. Extracts trial number from task_id when available

Usage:
    uv run python fundamental_ocean/migration/programmatic_verification_migration.py
    uv run python fundamental_ocean/migration/programmatic_verification_migration.py --dry-run
    uv run python fundamental_ocean/migration/programmatic_verification_migration.py --batch-size 1000
"""

import argparse
import json
import re
from datetime import datetime
from typing import Dict, Optional, Any
import psycopg2
from psycopg2.extras import RealDictCursor
from fundamental_ocean.cli.config import get_database_url


def convert_datetime_to_iso(value: Any) -> Any:
    """
    Convert datetime objects to ISO format strings for JSON serialization.

    Args:
        value: Any value that might contain datetime objects

    Returns:
        The value with datetime objects converted to ISO format strings
    """
    if isinstance(value, datetime):
        return value.isoformat()
    elif isinstance(value, dict):
        return {k: convert_datetime_to_iso(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [convert_datetime_to_iso(item) for item in value]
    else:
        return value


def extract_trial_number(task_id: str) -> Optional[int]:
    """
    Extract trial/run number from task_id.

    Examples:
        "Task_35_run_1" -> 1
        "Task_42_run_5" -> 5
        "Task_123" -> None
    """
    match = re.search(r"_run_(\d+)$", task_id)
    if match:
        return int(match.group(1))
    return None


def find_matching_execution(
    conn,
    benchmark_run_id: str,  # This is the run_id from benchmark_programmatic_scores
    original_task_id: str,
    trial_number: Optional[int] = None,
    run_id: Optional[
        str
    ] = None,  # Same as benchmark_run_id, used for agent_trace matching
) -> Optional[Dict]:
    """
    Find the matching execution trace for a programmatic score.

    Args:
        benchmark_run_id: The run_id from benchmark_programmatic_scores table,
                         maps to benchmark_run_id in traces table
        original_task_id: The task_id to match
        trial_number: Trial number for disambiguation and verification_id creation
        run_id: Same as benchmark_run_id, used for matching agent_traces.trace_id

    The mapping logic:
    1. If run_id is provided, match by agent_traces.trace_id (most accurate)
    2. Otherwise, match by benchmark_run_id and task_id
    3. If multiple executions exist for same task, use trial_number to disambiguate
    4. Check trial_number in agent_traces metadata/langgraph_trace if available
    """
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        # If we have a run_id, try to find execution by agent_trace.trace_id
        if run_id:
            query = """
                SELECT 
                    t.id as trace_id,
                    t.task_id,
                    t.benchmark_run_id,
                    t.verification_ids,
                    t.metadata as trace_metadata,
                    t.agent_trace_id,
                    at.trace_id as agent_trace_id_str,
                    at.langgraph_trace,
                    at.tools
                FROM traces t
                JOIN agent_traces at ON t.agent_trace_id = at.id
                WHERE t.trace_type = 'benchmark'
                  AND at.trace_id = %s
                  AND t.benchmark_run_id = %s
                  AND t.task_id = %s
            """
            cur.execute(query, (run_id, benchmark_run_id, original_task_id))
            result = cur.fetchone()
            if result:
                return result

        # Fallback to original matching logic
        query = """
            SELECT 
                t.id as trace_id,
                t.task_id,
                t.benchmark_run_id,
                t.verification_ids,
                t.metadata as trace_metadata,
                t.agent_trace_id,
                at.trace_id as agent_trace_id_str,
                at.langgraph_trace,
                at.tools
            FROM traces t
            LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
            WHERE t.trace_type = 'benchmark'
              AND t.benchmark_run_id = %s
              AND t.task_id = %s
            ORDER BY t.created_at
        """

        cur.execute(query, (benchmark_run_id, original_task_id))
        executions = cur.fetchall()

        if not executions:
            return None

        # If only one execution, return it
        if len(executions) == 1:
            return executions[0]

        # If multiple executions and we have trial_number, try to match
        if trial_number is not None:
            # First try to find by trial_number in metadata
            for exec in executions:
                # Check in trace metadata
                if exec.get("trace_metadata") and isinstance(
                    exec["trace_metadata"], dict
                ):
                    if exec["trace_metadata"].get("trial_number") == trial_number:
                        return exec

                # Check in langgraph_trace if available
                if exec.get("langgraph_trace") and isinstance(
                    exec["langgraph_trace"], dict
                ):
                    # Check in langgraph_trace metadata
                    metadata = exec["langgraph_trace"].get("metadata", {})
                    if metadata.get("trial_number") == trial_number:
                        return exec

                    # Also check runs for trial_number
                    runs = exec["langgraph_trace"].get("runs", [])
                    for run in runs:
                        if (
                            isinstance(run, dict)
                            and run.get("metadata", {}).get("trial_number")
                            == trial_number
                        ):
                            return exec

            # If no metadata match, use positional matching
            if len(executions) >= trial_number:
                return executions[trial_number - 1]

        # Otherwise return the first execution
        return executions[0]


def migrate_programmatic_scores(
    conn, batch_size: int = 1000, dry_run: bool = False
) -> Dict[str, int]:
    """
    Migrate programmatic scores from benchmark_programmatic_scores to verification_results.
    """
    stats = {
        "total": 0,
        "migrated": 0,
        "execution_not_found": 0,
        "already_exists": 0,
        "errors": 0,
    }

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        # First, check if benchmark_programmatic_scores table exists
        cur.execute("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_name = 'benchmark_programmatic_scores'
            )
        """)

        if not cur.fetchone()["exists"]:
            print("❌ Table 'benchmark_programmatic_scores' does not exist!")
            return stats

        # Get total count
        cur.execute("SELECT COUNT(*) as count FROM benchmark_programmatic_scores")
        total_count = cur.fetchone()["count"]
        print(f"📊 Found {total_count} programmatic scores to migrate")

        # Get column information to understand the schema
        cur.execute("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'benchmark_programmatic_scores'
            ORDER BY ordinal_position
        """)
        columns_info = cur.fetchall()
        column_names = [col["column_name"] for col in columns_info]
        print(f"📋 Available columns: {', '.join(column_names)}")

        # Get a sample row to understand the data
        cur.execute("SELECT * FROM benchmark_programmatic_scores LIMIT 1")
        sample = cur.fetchone()
        if sample:
            print("📝 Sample data structure:")
            for key, value in sample.items():
                print(f"   - {key}: {type(value).__name__} = {str(value)[:50]}...")

        print("\nℹ️  Using run_id from benchmark_programmatic_scores table")
        print("   run_id maps to benchmark_run_id in traces table")

        # Process in batches
        offset = 0
        while True:
            # Fetch batch of programmatic scores - get all columns
            cur.execute(
                """
                SELECT *
                FROM benchmark_programmatic_scores
                ORDER BY created_at
                LIMIT %s OFFSET %s
            """,
                (batch_size, offset),
            )

            scores = cur.fetchall()
            if not scores:
                break

            print(f"\n🔄 Processing batch: {offset + 1} to {offset + len(scores)}")

            for score in scores:
                stats["total"] += 1

                # Find matching execution
                execution = find_matching_execution(
                    conn,
                    score["run_id"],  # run_id acts as benchmark_run_id
                    score["original_task_id"],
                    score.get("trial_number"),
                    score["run_id"],  # Also pass as run_id for agent_trace matching
                )

                if not execution:
                    error_msg = f"  ❌ No execution found for: {score['run_id']}/{score['original_task_id']}"
                    print(error_msg)

                    # Debug: Check what exists in the database
                    if stats["execution_not_found"] == 0:  # Only debug first failure
                        with conn.cursor(cursor_factory=RealDictCursor) as debug_cur:
                            # Check if any traces exist with this benchmark_run_id
                            debug_cur.execute(
                                "SELECT COUNT(*) as count FROM traces WHERE benchmark_run_id = %s",
                                (score["run_id"],),
                            )
                            count = debug_cur.fetchone()["count"]
                            print(
                                f"     Debug: Found {count} traces with benchmark_run_id = {score['run_id']}"
                            )

                            # Check if any traces exist with this task_id
                            debug_cur.execute(
                                "SELECT COUNT(*) as count FROM traces WHERE task_id = %s",
                                (score["original_task_id"],),
                            )
                            count = debug_cur.fetchone()["count"]
                            print(
                                f"     Debug: Found {count} traces with task_id = {score['original_task_id']}"
                            )

                            # Check if run_id exists in agent_traces
                            debug_cur.execute(
                                "SELECT COUNT(*) as count FROM agent_traces WHERE trace_id = %s",
                                (score["run_id"],),
                            )
                            count = debug_cur.fetchone()["count"]
                            print(
                                f"     Debug: Found {count} agent_traces with trace_id = {score['run_id']}"
                            )

                            # Show sample traces to understand the data
                            debug_cur.execute(
                                "SELECT benchmark_run_id, task_id FROM traces WHERE trace_type = 'benchmark' LIMIT 5"
                            )
                            samples = debug_cur.fetchall()
                            print("     Debug: Sample benchmark traces:")
                            for sample in samples:
                                print(
                                    f"       - benchmark_run_id: {sample['benchmark_run_id']}, task_id: {sample['task_id']}"
                                )

                    stats["execution_not_found"] += 1
                    continue

                # Extract trial number from task_id if not provided
                trial_num = score.get("trial_number")
                if trial_num is None and execution["task_id"]:
                    trial_num = extract_trial_number(execution["task_id"])

                # Create verification_id based on trial number
                # Use trial_number if available, otherwise default to 0
                verification_num = trial_num if trial_num is not None else 0
                verification_id = f"programmatic_{verification_num}"

                if dry_run:
                    print(
                        f"  🔸 DRY-RUN: Would migrate score for {execution['trace_id']}"
                    )
                    print(f"     - run_id: {score['run_id']}")
                    print(f"     - task_id: {score['original_task_id']}")
                    print(f"     - verification_id: {verification_id}")
                    print(f"     - score: {score['score']}")
                    print(f"     - trial_number: {trial_num}")

                    # Show what would be in metadata
                    excluded_fields = {
                        "run_id",
                        "trial_number",
                        "original_task_id",
                        "score",
                        "created_at",
                        "metadata",
                    }
                    extra_fields = {
                        k: v
                        for k, v in score.items()
                        if k not in excluded_fields and v is not None
                    }
                    if extra_fields:
                        print(
                            f"     - extra fields for metadata: {list(extra_fields.keys())}"
                        )

                    stats["migrated"] += 1
                    continue

                try:
                    # Check if programmatic verification result already exists
                    cur.execute(
                        """
                        SELECT 1 FROM verification_results
                        WHERE trace_id = %s AND verification_id = %s AND type = 'programmatic'
                    """,
                        (execution["trace_id"], verification_id),
                    )

                    if cur.fetchone():
                        print(
                            f"  ⏭️  Already exists: {execution['trace_id']}/{verification_id}"
                        )
                        stats["already_exists"] += 1
                        continue

                    # Build metadata from all extra fields
                    metadata = {}

                    # Add existing metadata if present
                    if score.get("metadata"):
                        if isinstance(score["metadata"], dict):
                            # Convert any datetime objects in existing metadata
                            converted_metadata = convert_datetime_to_iso(
                                score["metadata"]
                            )
                            metadata.update(converted_metadata)
                        else:
                            metadata["original_metadata"] = convert_datetime_to_iso(
                                score["metadata"]
                            )

                    # Add all other fields to metadata except the ones we're using directly
                    excluded_fields = {
                        "run_id",
                        "trial_number",
                        "original_task_id",
                        "score",
                        "created_at",
                        "metadata",
                    }
                    for key, value in score.items():
                        if key not in excluded_fields and value is not None:
                            metadata[key] = convert_datetime_to_iso(value)

                    # Add information about the migration
                    metadata["migrated_from"] = "benchmark_programmatic_scores"
                    metadata["migration_date"] = datetime.now().isoformat()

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
                            execution["trace_id"],
                            score["original_task_id"],
                            score["run_id"],  # run_id acts as benchmark_run_id
                            "programmatic",
                            score["score"],
                            json.dumps(metadata) if metadata else None,
                            score.get("created_at"),
                        ),
                    )

                    # Update verification_ids array in traces table if needed
                    if execution["verification_ids"] is None:
                        verification_ids = [verification_id]
                    else:
                        verification_ids = list(execution["verification_ids"])
                        if verification_id not in verification_ids:
                            verification_ids.append(verification_id)

                    cur.execute(
                        """
                        UPDATE traces 
                        SET verification_ids = %s
                        WHERE id = %s
                    """,
                        (verification_ids, execution["trace_id"]),
                    )

                    print(
                        f"  ✅ Migrated: {execution['trace_id']}/{verification_id} (score: {score['score']})"
                    )
                    stats["migrated"] += 1

                    # Commit every 100 records
                    if stats["migrated"] % 100 == 0:
                        conn.commit()

                except Exception as e:
                    print(f"  ❌ Error migrating score: {e}")
                    stats["errors"] += 1
                    conn.rollback()
                    continue

            offset += batch_size

            # Progress update
            progress = (offset / total_count) * 100 if total_count > 0 else 100
            print(
                f"\n📈 Progress: {min(progress, 100):.1f}% ({min(offset, total_count)}/{total_count})"
            )

    # Final commit
    if not dry_run:
        conn.commit()

    return stats


def main():
    """Main function."""
    parser = argparse.ArgumentParser(
        description="Migrate benchmark_programmatic_scores to verification_results"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run in dry-run mode (no database updates)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=1000,
        help="Number of records to process per batch (default: 1000)",
    )

    args = parser.parse_args()

    print("🚀 Starting programmatic verification migration")

    # Get database connection
    connection_string = get_database_url()
    if not connection_string:
        raise ValueError("DATABASE_URL environment variable not set")

    if args.dry_run:
        print("🔍 Running in DRY-RUN mode - no database changes will be made")

    # Connect to database
    conn = None
    try:
        print("🔌 Connecting to database...")
        conn = psycopg2.connect(connection_string)
        conn.autocommit = False
        print("✅ Connected to database")

        # Run migration
        print(f"🔄 Starting migration with batch size: {args.batch_size}")
        stats = migrate_programmatic_scores(conn, args.batch_size, args.dry_run)

        # Print summary
        print("\n" + "=" * 50)
        print("📊 Migration Summary:")
        print(f"  Total records processed: {stats['total']}")
        print(f"  ✅ Successfully migrated: {stats['migrated']}")
        print(f"  ⏭️  Already exists: {stats['already_exists']}")
        print(f"  ❌ Execution not found: {stats['execution_not_found']}")
        print(f"  ❌ Errors: {stats['errors']}")
        print("=" * 50)

        if stats["execution_not_found"] > 0:
            print("\n⚠️  Some programmatic scores could not be linked to executions.")
            print("   This may happen if the executions haven't been migrated yet.")
            print("   Consider running the execution migration first.")

    except Exception as e:
        print(f"❌ Migration failed: {e}")
        if conn:
            conn.rollback()
        import traceback

        traceback.print_exc()
        raise
    finally:
        if conn:
            conn.close()
            print("\n🔌 Disconnected from database")


if __name__ == "__main__":
    main()
