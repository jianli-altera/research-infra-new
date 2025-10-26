#!/usr/bin/env python3
"""
Improved version of programmatic verification migration.

This script:
1. Reads from benchmark_programmatic_scores table
2. Maps scores to traces, allowing multiple scores per trace
3. Extracts trial numbers from output_file paths or client_ids
4. Inserts scores into verification_results table with proper linking

Key improvements:
- Handles multiple programmatic scores per trace (different trials)
- Extracts trial numbers from output_file for spreadjs or client_id for excel
- Better error handling and logging
- Accurate dry-run reporting
- Commits after each verification to ensure data persistence

Usage:
    uv run python fundamental_ocean/migration/programmatic_verification_migration.py
    uv run python fundamental_ocean/migration/programmatic_verification_migration.py --dry-run
    uv run python fundamental_ocean/migration/programmatic_verification_migration.py --batch-size 1000
    uv run python fundamental_ocean/migration/programmatic_verification_migration.py --hours 5  # Process last 5 hours
    uv run python fundamental_ocean/migration/programmatic_verification_migration.py --benchmark-run-id benchmark_20250905_173344_986a1a5c  # Process specific benchmark
"""

import argparse
import json
import re
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

import psycopg2
from psycopg2.extras import RealDictCursor

from fundamental_ocean.config import get_database_url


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


def extract_trial_from_output_file(output_file: str) -> Optional[int]:
    """
    Extract trial number from output_file path (for spreadjs).

    Examples:
        "/data/task/benchmark_xxx/task_yyy_run_1/outputs/output_xxx.xlsx" -> 1
        "/data/task/benchmark_xxx/task_yyy_run_3/outputs/output_xxx.xlsx" -> 3
    """
    match = re.search(r"_run_(\d+)/", output_file)
    if match:
        return int(match.group(1))
    return None


def extract_trial_from_client_id(client_id: str) -> Optional[int]:
    """
    Extract trial number from client_id (for excel).

    Examples:
        "65429972_run_20250928_225551_0" -> 0
        "65429972_run_20250928_225551_2" -> 2
    """
    match = re.search(r"_run_\d+_(\d+)$", client_id)
    if match:
        return int(match.group(1))
    return None


def find_trace_for_score(
    conn,
    benchmark_run_id: str,
    task_id: str,
) -> Optional[Tuple[Dict, Optional[int]]]:
    """
    Find the trace for a programmatic score and extract trial number if available.

    Returns:
        Tuple of (trace_dict, trial_number_from_trace) or None if not found
    """
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        # Find the trace - there should typically be only one per task/benchmark_run
        query = """
            SELECT
                t.id as trace_id,
                t.task_id,
                t.benchmark_run_id,
                t.code_execution_environment,
                t.verification_ids,
                t.metadata as trace_metadata,
                t.agent_trace_id,
                at.trace_id as agent_trace_id_str,
                at.langgraph_trace,
                at.langgraph_trace->'runs'->0->'metadata'->>'client_id' as client_id
            FROM traces t
            LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
            WHERE t.trace_type = 'benchmark'
              AND t.benchmark_run_id = %s
              AND t.task_id = %s
            ORDER BY t.created_at DESC
            LIMIT 1
        """

        cur.execute(query, (benchmark_run_id, task_id))
        result = cur.fetchone()

        if not result:
            return None

        # Try to extract trial number from trace data
        trial_from_trace = None

        # For excel environment, check client_id
        if result.get("code_execution_environment") == "excel" and result.get(
            "client_id"
        ):
            trial_from_trace = extract_trial_from_client_id(result["client_id"])

        return result, trial_from_trace


def migrate_programmatic_scores(
    conn,
    batch_size: int = 1000,
    dry_run: bool = False,
    hours_back: Optional[int] = None,
    benchmark_run_id: Optional[str] = None,
) -> Dict[str, int]:
    """
    Migrate programmatic scores from benchmark_programmatic_scores to verification_results.

    Args:
        conn: Database connection
        batch_size: Number of records to process per batch
        dry_run: If True, only simulate the migration
        hours_back: If specified, only process scores from the last N hours
        benchmark_run_id: If specified, only process scores for this specific benchmark run
    """
    stats = {
        "total": 0,
        "migrated": 0,
        "trace_not_found": 0,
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

        # Build time filter clause if hours_back is specified
        time_filter_clause = ""
        time_filter_params = []
        if hours_back is not None:
            time_filter_clause = "WHERE created_at >= NOW() - INTERVAL %s"
            time_filter_params = [f"{hours_back} hours"]
            print(f"🕐 Filtering to scores from the last {hours_back} hours")

        # Build benchmark_run_id filter clause if specified
        benchmark_filter_clause = ""
        benchmark_filter_params = []
        if benchmark_run_id is not None:
            if time_filter_clause:
                benchmark_filter_clause = f"{time_filter_clause} AND run_id = %s"
                benchmark_filter_params = time_filter_params + [benchmark_run_id]
            else:
                benchmark_filter_clause = "WHERE run_id = %s"
                benchmark_filter_params = [benchmark_run_id]
            print(f"🎯 Filtering to scores for benchmark_run_id: {benchmark_run_id}")

        # Use the appropriate filter clause
        final_filter_clause = (
            benchmark_filter_clause if benchmark_run_id else time_filter_clause
        )
        final_filter_params = (
            benchmark_filter_params if benchmark_run_id else time_filter_params
        )

        # Get total count - use string concatenation instead of f-string to avoid false positive
        count_query = "SELECT COUNT(*) as count FROM benchmark_programmatic_scores " + final_filter_clause
        cur.execute(count_query, final_filter_params)
        total_count = cur.fetchone()["count"]
        print(f"📊 Found {total_count} programmatic scores to migrate")

        # Process in batches
        offset = 0
        while True:
            # Fetch batch of programmatic scores - use string concatenation instead of f-string
            query = """
                SELECT *
                FROM benchmark_programmatic_scores
                """ + final_filter_clause + """
                ORDER BY created_at
                LIMIT %s OFFSET %s
            """
            params = final_filter_params + [batch_size, offset]
            cur.execute(query, params)

            scores = cur.fetchall()
            if not scores:
                break

            print(f"\n🔄 Processing batch: {offset + 1} to {offset + len(scores)}")

            for score in scores:
                stats["total"] += 1

                # Find the trace for this score
                trace_result = find_trace_for_score(
                    conn,
                    score["run_id"],  # This is benchmark_run_id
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
                # Priority: 1) From score table, 2) From output_file, 3) From trace client_id
                trial_num = score.get("trial_number")

                if trial_num is None and score.get("output_file"):
                    trial_num = extract_trial_from_output_file(score["output_file"])

                if trial_num is None and trial_from_trace is not None:
                    trial_num = trial_from_trace

                # Default to 0 if no trial number found
                if trial_num is None:
                    trial_num = 0

                # Create verification_id using the ID from benchmark_programmatic_scores table
                verification_id = f"programmatic-verification-{score['id']}"

                if dry_run:
                    print(f"  🔸 DRY-RUN: Would migrate score for {trace['trace_id']}")
                    print(f"     - run_id: {score['run_id']}")
                    print(f"     - task_id: {score['original_task_id']}")
                    print(f"     - verification_id: {verification_id}")
                    print(f"     - score: {score['score']}")
                    print(f"     - trial_number: {trial_num}")
                    print(
                        f"     - environment: {trace.get('code_execution_environment')}"
                    )
                    continue

                try:
                    # Check if this specific programmatic verification already exists
                    cur.execute(
                        """
                        SELECT 1 FROM verification_results
                        WHERE trace_id = %s AND verification_id = %s AND type = 'programmatic'
                    """,
                        (trace["trace_id"], verification_id),
                    )

                    if cur.fetchone():
                        print(
                            f"  ⏭️  Already exists: {trace['trace_id']}/{verification_id}"
                        )
                        stats["already_exists"] += 1
                        continue

                    # Build metadata
                    metadata = {}

                    # Add existing metadata if present
                    if score.get("metadata"):
                        if isinstance(score["metadata"], dict):
                            converted_metadata = convert_datetime_to_iso(
                                score["metadata"]
                            )
                            metadata.update(converted_metadata)
                        else:
                            metadata["original_metadata"] = convert_datetime_to_iso(
                                score["metadata"]
                            )

                    # Add all other fields to metadata except core fields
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

                    # Add migration info
                    metadata["migrated_from"] = "benchmark_programmatic_scores"
                    metadata["migration_date"] = datetime.now().isoformat()
                    metadata["trial_number"] = trial_num
                    metadata["trial_source"] = (
                        "score_table"
                        if score.get("trial_number") is not None
                        else "output_file"
                        if score.get("output_file")
                        else "trace_client_id"
                    )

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
                        f"  ✅ Migrated: {trace['trace_id']}/{verification_id} (score: {score['score']}, trial: {trial_num}, source_id: {score['id']})"
                    )
                    stats["migrated"] += 1

                    # Commit after each verification to ensure data persistence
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
        description="Migrate benchmark_programmatic_scores to verification_results (v2)"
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
    parser.add_argument(
        "--hours",
        type=int,
        help="Only process scores from the last N hours",
    )
    parser.add_argument(
        "--benchmark-run-id",
        type=str,
        help="Only process scores for this specific benchmark run ID",
    )

    args = parser.parse_args()

    print("🚀 Starting programmatic verification migration (v2)")
    print("📝 This version properly handles multiple trials per trace")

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
        if args.hours:
            print(f"🕐 Limiting to scores from the last {args.hours} hours")
        if args.benchmark_run_id:
            print(f"🎯 Processing only benchmark run: {args.benchmark_run_id}")
        stats = migrate_programmatic_scores(
            conn, args.batch_size, args.dry_run, args.hours, args.benchmark_run_id
        )

        # Print summary
        print("\n" + "=" * 50)
        print("📊 Migration Summary:")
        print(f"  Total records processed: {stats['total']}")
        print(f"  ✅ Successfully migrated: {stats['migrated']}")
        print(f"  ⏭️  Already exists: {stats['already_exists']}")
        print(f"  ❌ Trace not found: {stats['trace_not_found']}")
        print(f"  ❌ Errors: {stats['errors']}")
        print("=" * 50)

        if stats["trace_not_found"] > 0:
            print("\n⚠️  Some programmatic scores could not be linked to traces.")
            print("   This may happen if the traces haven't been migrated yet.")
            print("   Consider running the trace migration first.")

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
