"""Unified status management for executions and benchmark runs.

This module provides a centralized interface for updating execution status
with automatic dual-writes to ensure consistency across:
1. executions.status + executions.status_reason (source of truth)
2. ocean_benchmark_runs.status_by_execution_id (for fast aggregation)
3. ocean_benchmark_runs.status (overall benchmark run status)

All updates are performed atomically within transactions to ensure consistency.
"""

import json
from datetime import datetime
from typing import Dict, Optional

from fundamental_ocean.db.database import Database
from fundamental_ocean.models import BenchmarkRunStatus, ExecutionStatus


class StatusManager:
    """Centralized status management for executions and benchmark runs."""

    def __init__(self, db: Database):
        """Initialize the status manager.

        Args:
            db: Database instance for executing queries
        """
        self.db = db

    def update_execution_status(
        self,
        execution_id: str,
        status: ExecutionStatus,
        status_reason: Optional[str] = None,
        benchmark_run_id: Optional[str] = None,
    ) -> bool:
        """Update execution status with dual-write to both executions and benchmark_runs tables.

        This function ensures consistent status updates across:
        1. executions.status + executions.status_reason (primary source)
        2. ocean_benchmark_runs.status_by_execution_id (if benchmark_run_id provided)
        3. ocean_benchmark_runs.status (auto-calculated based on all execution statuses)

        All updates are performed in a transaction for atomicity.

        Args:
            execution_id: The execution ID (UUID) to update
            status: New ExecutionStatus enum value
            status_reason: Optional human-readable reason (especially for failures)
            benchmark_run_id: Optional benchmark run ID for dual-write to benchmark_runs

        Returns:
            True if update successful, False otherwise

        Example:
            >>> status_mgr = StatusManager(db)
            >>> status_mgr.update_execution_status(
            ...     execution_id="abc-123-uuid",
            ...     status=ExecutionStatus.COMPLETED,
            ...     benchmark_run_id="benchmark_20250101_120000"
            ... )
            True
        """
        try:
            with self.db.transaction():
                # Step 1: Update executions table (source of truth)
                update_query = """
                    UPDATE executions
                    SET status = %(status)s::execution_status_enum,
                        status_reason = %(status_reason)s
                    WHERE id = %(execution_id)s
                    RETURNING id, benchmark_run_id
                """

                result = self.db.execute(
                    update_query,
                    {
                        "execution_id": execution_id,
                        "status": status.value,
                        "status_reason": status_reason,
                    },
                )

                if not result or len(result) == 0:
                    print(f"Execution not found: {execution_id}")
                    return False

                # Get benchmark_run_id from execution if not provided
                if benchmark_run_id is None:
                    benchmark_run_id = result[0].get("benchmark_run_id")

                # Step 2: Update ocean_benchmark_runs.status_by_execution_id if benchmark_run_id exists
                if benchmark_run_id:
                    # Fetch current status_by_execution_id
                    fetch_query = """
                        SELECT status_by_execution_id, status
                        FROM ocean_benchmark_runs
                        WHERE run_id = %(benchmark_run_id)s
                    """

                    run_result = self.db.execute(
                        fetch_query,
                        {"benchmark_run_id": benchmark_run_id},
                    )

                    if run_result and len(run_result) > 0:
                        # Merge execution status into status_by_execution_id
                        current_statuses = (
                            run_result[0].get("status_by_execution_id") or {}
                        )
                        current_statuses[execution_id] = status.value

                        # Auto-calculate overall benchmark status
                        overall_status = self._calculate_overall_status(
                            current_statuses
                        )

                        # Update ocean_benchmark_runs
                        update_run_query = """
                            UPDATE ocean_benchmark_runs
                            SET status_by_execution_id = %(status_by_execution_id)s,
                                status = %(overall_status)s,
                                updated_at = %(updated_at)s
                            WHERE run_id = %(benchmark_run_id)s
                        """

                        self.db.execute(
                            update_run_query,
                            {
                                "status_by_execution_id": json.dumps(current_statuses),
                                "overall_status": overall_status.value
                                if overall_status
                                else None,
                                "updated_at": datetime.now(),
                                "benchmark_run_id": benchmark_run_id,
                            },
                        )

                return True

        except Exception as e:
            print(f"Error updating execution status: {e}")
            return False

    def bulk_update_execution_status(
        self,
        benchmark_run_id: str,
        execution_statuses: Dict[str, ExecutionStatus],
        overall_status: Optional[BenchmarkRunStatus] = None,
    ) -> bool:
        """Update multiple execution statuses at once.

        Useful for bulk operations like cancelling all executions in a benchmark run.

        Args:
            benchmark_run_id: The benchmark run ID
            execution_statuses: Dict mapping execution_id -> ExecutionStatus
            overall_status: Optional explicit overall status (otherwise auto-calculated)

        Returns:
            True if all updates successful, False otherwise
        """
        try:
            with self.db.transaction():
                # Step 1: Update all execution records
                for execution_id, status in execution_statuses.items():
                    update_query = """
                        UPDATE executions
                        SET status = %(status)s::execution_status_enum
                        WHERE id = %(execution_id)s
                    """

                    self.db.execute(
                        update_query,
                        {
                            "execution_id": execution_id,
                            "status": status.value,
                        },
                    )

                # Step 2: Update ocean_benchmark_runs
                fetch_query = """
                    SELECT status_by_execution_id
                    FROM ocean_benchmark_runs
                    WHERE run_id = %(benchmark_run_id)s
                """

                run_result = self.db.execute(
                    fetch_query,
                    {"benchmark_run_id": benchmark_run_id},
                )

                if run_result and len(run_result) > 0:
                    # Merge execution statuses
                    current_statuses = run_result[0].get("status_by_execution_id") or {}
                    for execution_id, status in execution_statuses.items():
                        current_statuses[execution_id] = status.value

                    # Calculate overall status if not provided
                    if overall_status is None:
                        overall_status = self._calculate_overall_status(
                            current_statuses
                        )

                    # Update ocean_benchmark_runs
                    update_run_query = """
                        UPDATE ocean_benchmark_runs
                        SET status_by_execution_id = %(status_by_execution_id)s,
                            status = %(overall_status)s,
                            updated_at = %(updated_at)s
                        WHERE run_id = %(benchmark_run_id)s
                    """

                    self.db.execute(
                        update_run_query,
                        {
                            "status_by_execution_id": json.dumps(current_statuses),
                            "overall_status": overall_status.value
                            if overall_status
                            else None,
                            "updated_at": datetime.now(),
                            "benchmark_run_id": benchmark_run_id,
                        },
                    )

                return True

        except Exception as e:
            print(f"Error bulk updating execution statuses: {e}")
            return False

    def update_benchmark_run_status(
        self,
        benchmark_run_id: str,
        overall_status: BenchmarkRunStatus,
    ) -> bool:
        """Update only the overall benchmark run status (no execution updates).

        Use this for cases where you need to update the benchmark run status
        independently of any executions (e.g., marking as CANCELLED when no
        executions exist yet).

        Args:
            benchmark_run_id: The benchmark run ID
            overall_status: The overall benchmark run status to set

        Returns:
            True if update successful, False otherwise

        Example:
            >>> status_mgr = StatusManager(db)
            >>> status_mgr.update_benchmark_run_status(
            ...     benchmark_run_id="benchmark_20250101_120000",
            ...     overall_status=BenchmarkRunStatus.CANCELLED
            ... )
            True
        """
        try:
            update_query = """
                UPDATE ocean_benchmark_runs
                SET status = %(overall_status)s,
                    updated_at = %(updated_at)s
                WHERE run_id = %(benchmark_run_id)s
            """

            self.db.execute(
                update_query,
                {
                    "overall_status": overall_status.value,
                    "updated_at": datetime.now(),
                    "benchmark_run_id": benchmark_run_id,
                },
            )

            return True

        except Exception as e:
            print(f"Error updating benchmark run status: {e}")
            return False

    def _calculate_overall_status(
        self, execution_statuses: Dict[str, str]
    ) -> Optional[BenchmarkRunStatus]:
        """Calculate overall benchmark status from execution statuses.

        Logic:
        - ANALYSING: If any execution is in ANALYSING status
        - COMPLETED: If all executions are in terminal states
        - None: Otherwise (still running)

        Args:
            execution_statuses: Dict of execution_id -> status string

        Returns:
            BenchmarkRunStatus or None
        """
        if not execution_statuses:
            return None

        # Convert string statuses to ExecutionStatus enums
        statuses = [ExecutionStatus(s) for s in execution_statuses.values()]

        # Check if any executions are ANALYSING
        if any(s == ExecutionStatus.ANALYSING for s in statuses):
            return BenchmarkRunStatus.ANALYSING

        # Check if all executions are in terminal states
        if all(s.is_terminal for s in statuses):
            return BenchmarkRunStatus.COMPLETED

        # Still in progress
        return BenchmarkRunStatus.RUNNING
