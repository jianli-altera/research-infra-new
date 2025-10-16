#!/usr/bin/env python3
"""
Programmatic verification migration utilities.
"""

import json
from typing import Dict
from datetime import datetime
from psycopg2.extras import RealDictCursor
from fundamental_ocean.migration.programmatic_verification_migration import (
    find_trace_for_score,
    convert_datetime_to_iso,
)


def migrate_programmatic_scores_for_benchmark(
    conn,
    benchmark_run_id: str,
    dry_run: bool = False,
) -> Dict[str, int]:
    """
    Migrate programmatic scores for a specific benchmark_run_id.
    This is a modified version of the main migration function that filters by benchmark_run_id.

    Args:
        conn: Database connection
        benchmark_run_id: Benchmark run ID to migrate scores for
        dry_run: If True, only show what would be done

    Returns:
        Dictionary with migration statistics
    """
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
