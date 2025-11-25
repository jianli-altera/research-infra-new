#!/usr/bin/env python3
"""
Backfill script to populate executions.status from ocean_benchmark_runs.status_by_execution_id.

This script reads status data from ocean_benchmark_runs.status_by_execution_id (the old
source of truth) and populates the new executions.status column for executions that are
missing status values. This is needed for pre-migration data.

Going forward, the unified StatusManager writes to executions.status as the source of truth
and syncs to ocean_benchmark_runs.status_by_execution_id for aggregation.

Usage:
    # Backfill specific benchmark run
    python backfill_ocean_status.py --run-id benchmark_20251031_233648_b2587853

    # Backfill all runs from last N days
    python backfill_ocean_status.py --days 7

    # Dry run (no writes)
    python backfill_ocean_status.py --days 7 --dry-run
"""

import argparse
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fundamental_ocean import Ocean
from fundamental_ocean.models import ExecutionStatus

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def get_status_map_from_benchmark_run(
    ocean: Ocean, benchmark_run_id: str
) -> Dict[str, ExecutionStatus]:
    """
    Get status data from ocean_benchmark_runs.status_by_execution_id.

    This reads from the old source of truth (status_by_execution_id) to backfill
    the new source of truth (executions.status column).

    Args:
        ocean: Ocean SDK instance
        benchmark_run_id: The benchmark run ID

    Returns:
        Dict mapping execution_id -> ExecutionStatus from status_by_execution_id
    """
    status_map = {}

    try:
        # Get the benchmark run with status_by_execution_id
        benchmark_run = ocean.benchmark_runs.get_by_id(benchmark_run_id)
        if not benchmark_run:
            logger.warning(f"Benchmark run not found: {benchmark_run_id}")
            return status_map

        # Extract status_by_execution_id (old source of truth)
        if benchmark_run.status_by_execution_id:
            status_map = dict(benchmark_run.status_by_execution_id)
            logger.info(
                f"Found {len(status_map)} execution statuses in "
                f"ocean_benchmark_runs.status_by_execution_id for {benchmark_run_id}"
            )
        else:
            logger.warning(
                f"No status_by_execution_id data found for {benchmark_run_id}. "
                f"Cannot backfill executions.status without source data."
            )

    except Exception as e:
        logger.error(
            f"Error reading status_by_execution_id for {benchmark_run_id}: {e}",
            exc_info=True,
        )

    return status_map


def backfill_benchmark_run(
    ocean: Ocean, benchmark_run_id: str, dry_run: bool = False
) -> bool:
    """
    Backfill executions.status from ocean_benchmark_runs.status_by_execution_id.

    Reads status data from the old source of truth (status_by_execution_id) and
    writes to the new source of truth (executions.status column).

    Args:
        ocean: Ocean SDK instance
        benchmark_run_id: The benchmark run ID to backfill
        dry_run: If True, only log what would be done without making changes

    Returns:
        True if backfill succeeded or was skipped, False on error
    """
    try:
        # Get status map from ocean_benchmark_runs.status_by_execution_id (old source)
        status_map = get_status_map_from_benchmark_run(ocean, benchmark_run_id)

        if not status_map:
            logger.warning(
                f"No status data in ocean_benchmark_runs.status_by_execution_id for {benchmark_run_id}, "
                f"skipping backfill"
            )
            return True

        # Get all executions for this benchmark run
        executions = ocean.executions.query(benchmark_run_id=benchmark_run_id)

        if not executions:
            logger.warning(f"No executions found for {benchmark_run_id}")
            return True

        # Check which executions need backfilling
        executions_to_update = []
        executions_already_set = 0

        for execution in executions:
            execution_id = execution.id
            if execution_id in status_map:
                # Check if status is already set
                if execution.status:
                    executions_already_set += 1
                else:
                    executions_to_update.append(
                        (execution_id, status_map[execution_id])
                    )

        logger.info(
            f"Found {len(executions)} executions: "
            f"{executions_already_set} already have status, "
            f"{len(executions_to_update)} need backfilling"
        )

        if not executions_to_update:
            logger.info(
                f"✓ All executions for {benchmark_run_id} already have status values"
            )
            return True

        if dry_run:
            logger.info(
                f"[DRY RUN] Would update {len(executions_to_update)} executions "
                f"for {benchmark_run_id}"
            )
            for exec_id, status in executions_to_update[:5]:  # Show first 5
                logger.info(f"[DRY RUN]   {exec_id} -> {status}")
            if len(executions_to_update) > 5:
                logger.info(f"[DRY RUN]   ... and {len(executions_to_update) - 5} more")
            return True

        # Perform backfill by updating each execution's status
        updated_count = 0
        failed_count = 0

        for execution_id, status in executions_to_update:
            try:
                # Use raw SQL update since we're backfilling the column directly
                query = "UPDATE executions SET status = %s WHERE id = %s"
                ocean.db.execute(query, (status.value, execution_id))
                updated_count += 1
                logger.debug(f"Updated {execution_id} -> {status}")
            except Exception as e:
                failed_count += 1
                logger.error(f"Failed to update {execution_id}: {e}")

        logger.info(
            f"✓ Backfilled {benchmark_run_id}: "
            f"{updated_count} updated, {failed_count} failed"
        )

        return failed_count == 0

    except Exception as e:
        logger.error(
            f"Error backfilling {benchmark_run_id}: {e}",
            exc_info=True,
        )
        return False


def get_benchmark_runs_to_backfill(
    ocean: Ocean, days: Optional[int] = None
) -> List[str]:
    """
    Get list of benchmark run IDs that need backfilling.

    Args:
        ocean: Ocean SDK instance
        days: Only consider runs from last N days (None = all runs)

    Returns:
        List of benchmark run IDs
    """
    try:
        # Calculate cutoff date if days specified
        cutoff_date = None
        if days:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)

        # Get all benchmark runs
        # Note: list() doesn't support since parameter, so we fetch all and filter
        all_runs = ocean.benchmark_runs.list(limit=1000)

        # Filter to runs with missing or incomplete status data
        runs_to_backfill = []
        for run in all_runs:
            # Filter by date if specified
            if cutoff_date and run.created_at:
                # Parse ISO format string to datetime for comparison
                run_created_at = datetime.fromisoformat(
                    run.created_at.replace("Z", "+00:00")
                )
                if run_created_at < cutoff_date:
                    continue

            # Check if status_by_execution_id is empty or has few entries
            status_count = (
                len(run.status_by_execution_id) if run.status_by_execution_id else 0
            )

            # If empty or suspiciously low, add to backfill list
            if status_count == 0:
                runs_to_backfill.append(run.benchmark_run_id)
            elif run.task_runs:
                # Calculate expected executions based on task_runs
                # task_runs is a dict of task_id -> dict (plain dicts from JSONB, not TaskRun objects)
                expected_executions = sum(
                    task_run.get("task_repeat_count", 0)
                    * (
                        1
                        + sum(
                            task_run.get(
                                "verifier_repeat_counts_per_task_repeat", {}
                            ).values()
                        )
                    )
                    for task_run in run.task_runs.values()
                )

                # If we have significantly fewer statuses than expected, backfill
                if status_count < expected_executions * 0.5:
                    runs_to_backfill.append(run.benchmark_run_id)

        logger.info(
            f"Found {len(runs_to_backfill)} benchmark runs needing backfill "
            f"out of {len(all_runs)} total runs"
        )

        return runs_to_backfill

    except Exception as e:
        logger.error(f"Error listing benchmark runs: {e}", exc_info=True)
        return []


def main():
    parser = argparse.ArgumentParser(
        description="Backfill missing status_by_execution_id in ocean_benchmark_runs"
    )
    parser.add_argument(
        "--run-id",
        type=str,
        help="Specific benchmark run ID to backfill",
    )
    parser.add_argument(
        "--days",
        type=int,
        help="Backfill runs from last N days (default: all runs)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without making changes",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose logging",
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    if args.dry_run:
        logger.info("🔍 DRY RUN MODE - No changes will be made")

    with Ocean() as ocean:
        if args.run_id:
            # Backfill specific run
            logger.info(f"Backfilling benchmark run: {args.run_id}")
            success = backfill_benchmark_run(ocean, args.run_id, dry_run=args.dry_run)
            exit(0 if success else 1)

        else:
            # Backfill multiple runs
            logger.info("Finding benchmark runs to backfill...")
            run_ids = get_benchmark_runs_to_backfill(ocean, days=args.days)

            if not run_ids:
                logger.info("✓ No benchmark runs need backfilling")
                exit(0)

            logger.info(f"Processing {len(run_ids)} benchmark runs...")

            success_count = 0
            failure_count = 0

            for i, run_id in enumerate(run_ids, 1):
                logger.info(f"[{i}/{len(run_ids)}] Processing {run_id}...")

                if backfill_benchmark_run(ocean, run_id, dry_run=args.dry_run):
                    success_count += 1
                else:
                    failure_count += 1

            logger.info("=" * 80)
            logger.info(
                f"Backfill complete: {success_count} succeeded, {failure_count} failed"
            )

            exit(0 if failure_count == 0 else 1)


if __name__ == "__main__":
    main()
