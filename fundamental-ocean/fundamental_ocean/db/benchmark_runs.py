"""Benchmark run database queries."""

import json
import warnings
from datetime import datetime
from typing import List, Optional, Tuple

from fundamental_ocean.db.database import Database
from fundamental_ocean.db.helpers.score_aggregation import (
    build_benchmark_run_score_query,
    build_task_score_query,
)
from fundamental_ocean.models import (
    BenchmarkRun,
    BenchmarkRunResponse,
    BenchmarkRunStatus,
    ExecutionStatus,
    ScoreStats,
    TaskScoreDetail,
)


class BenchmarkRunQueries:
    """Database queries for benchmark runs."""

    def __init__(self, database: Database):
        self.db = database

    def get_by_id(self, benchmark_run_id: str) -> Optional[BenchmarkRunResponse]:
        """Get a benchmark run by ID with computed fields and score breakdown.

        This method queries only the ocean_benchmark_runs table.
        For backward compatibility with legacy data, use the benchmarking service's
        LegacyBenchmarkRunQueries instead.
        """
        # Query 1: Get benchmark run with run-level scores
        cte_sql, score_columns = build_benchmark_run_score_query(
            include_task_breakdown=False
        )

        # Query ocean_benchmark_runs table only
        query = f"""
        WITH {cte_sql}
        SELECT
            br.run_id,
            br.task_runs,
            br.agent_server_url,
            br.description,
            br.agent_commit_id,
            br.api_url,
            br.created_at,
            br.updated_at,
            br.metadata,
            br.status,
            br.status_by_execution_id,
            {score_columns}
        FROM ocean_benchmark_runs br
        LEFT JOIN overall_stats os ON br.run_id = os.benchmark_run_id
        LEFT JOIN verification_stats vs ON br.run_id = vs.benchmark_run_id
        WHERE br.run_id = %s
        GROUP BY br.run_id, br.task_runs, br.agent_server_url, br.description,
                 br.agent_commit_id, br.api_url, br.created_at, br.updated_at,
                 br.metadata, br.status, br.status_by_execution_id,
                 os.overall_avg_score
        """

        result = self.db.execute(query, (benchmark_run_id,))
        if not result:
            return None

        row = result[0]

        # Parse task_runs
        task_runs_dict = (
            row["task_runs"]
            if isinstance(row["task_runs"], dict)
            else json.loads(row["task_runs"])
            if row["task_runs"]
            else {}
        )

        # Parse status_by_execution_id
        status_by_execution_id = (
            row["status_by_execution_id"]
            if isinstance(row["status_by_execution_id"], dict)
            else json.loads(row["status_by_execution_id"])
            if row["status_by_execution_id"]
            else {}
        )

        # Calculate total_executions from task_runs (sum of task_repeat_count)
        total_executions = sum(
            task_run.get("task_repeat_count", 0)
            for task_run in task_runs_dict.values()
            if isinstance(task_run, dict)
        )

        # Calculate execution_summary as map of ExecutionStatus to count
        execution_summary = {status: 0 for status in ExecutionStatus}
        if status_by_execution_id:
            for status_val in status_by_execution_id.values():
                try:
                    status_enum = ExecutionStatus(status_val)
                    execution_summary[status_enum] += 1
                except ValueError:
                    # Skip unknown status values
                    pass

        # Calculate completion percentage
        completion_pct = None
        if total_executions > 0:
            terminal_count = sum(
                count
                for status, count in execution_summary.items()
                if status.is_terminal
            )
            completion_pct = (terminal_count / total_executions) * 100

        # Parse run-level score statistics
        # If there are no valid verifications, set all score fields to None
        avg_programmatic_score = row.get("avg_programmatic_score")
        score_stats_by_type = None

        if avg_programmatic_score is not None and row.get("score_stats_by_type"):
            score_stats_raw = (
                row["score_stats_by_type"]
                if isinstance(row["score_stats_by_type"], dict)
                else json.loads(row["score_stats_by_type"])
            )
            if score_stats_raw:
                score_stats_by_type = {
                    type_name: ScoreStats(**stats)
                    for type_name, stats in score_stats_raw.items()
                }

        # Query 2: Get per-task score breakdown (only if run has valid scores)
        task_score_details = None
        if avg_programmatic_score is not None:
            task_score_query = build_task_score_query()
            task_score_result = self.db.execute(
                task_score_query, (benchmark_run_id, benchmark_run_id, benchmark_run_id)
            )

            if task_score_result:
                task_score_details = {}
                for task_row in task_score_result:
                    task_avg = task_row.get("avg_programmatic_score")
                    task_score_stats = None

                    # Only parse stats if task has valid scores
                    if task_avg is not None and task_row.get("score_stats_by_type"):
                        task_score_stats_raw = (
                            task_row["score_stats_by_type"]
                            if isinstance(task_row["score_stats_by_type"], dict)
                            else json.loads(task_row["score_stats_by_type"])
                        )
                        if task_score_stats_raw:
                            task_score_stats = {
                                type_name: ScoreStats(**stats)
                                for type_name, stats in task_score_stats_raw.items()
                            }

                    # Only include task if it has valid scores
                    if task_avg is not None:
                        task_score_details[task_row["task_id"]] = TaskScoreDetail(
                            task_id=task_row["task_id"],
                            avg_programmatic_score=task_avg,
                            score_stats_by_type=task_score_stats,
                        )

                # If no tasks have valid scores, set to None instead of empty dict
                if not task_score_details:
                    task_score_details = None

        return BenchmarkRunResponse(
            benchmark_run_id=row["run_id"],
            task_runs=task_runs_dict,
            agent_server_url=row.get("agent_server_url"),
            description=row.get("description"),
            agent_commit_id=row["agent_commit_id"],
            api_url=row["api_url"],
            created_at=row["created_at"].isoformat() if row["created_at"] else None,
            updated_at=row["updated_at"].isoformat() if row["updated_at"] else None,
            metadata=row["metadata"]
            if isinstance(row["metadata"], dict)
            else json.loads(row["metadata"])
            if row["metadata"]
            else {},
            status=BenchmarkRunStatus(row["status"]) if row["status"] else None,
            status_by_execution_id=status_by_execution_id,
            completion_percentage=completion_pct,
            total_executions=total_executions,
            execution_summary=execution_summary,
            avg_programmatic_score=avg_programmatic_score,
            score_stats_by_type=score_stats_by_type,
            task_score_details=task_score_details,
        )

    def get_status(self, benchmark_run_id: str) -> Optional[BenchmarkRun]:
        """Get detailed status information for a benchmark run."""
        query = """
        SELECT 
            run_id,
            task_runs,
            agent_server_url,
            description,
            agent_commit_id,
            api_url,
            created_at,
            updated_at,
            metadata,
            status,
            status_by_execution_id
        FROM ocean_benchmark_runs 
        WHERE run_id = %s
        """

        result = self.db.execute(query, (benchmark_run_id,))
        if not result:
            return None

        row = result[0]

        return BenchmarkRun(
            benchmark_run_id=row["run_id"],
            task_runs=row["task_runs"]
            if isinstance(row["task_runs"], dict)
            else json.loads(row["task_runs"])
            if row["task_runs"]
            else {},
            agent_server_url=row.get("agent_server_url"),
            description=row.get("description"),
            agent_commit_id=row["agent_commit_id"],
            api_url=row["api_url"],
            created_at=row["created_at"].isoformat() if row["created_at"] else None,
            updated_at=row["updated_at"].isoformat() if row["updated_at"] else None,
            metadata=row["metadata"]
            if isinstance(row["metadata"], dict)
            else json.loads(row["metadata"])
            if row["metadata"]
            else {},
            status=BenchmarkRunStatus(row["status"]) if row["status"] else None,
            status_by_execution_id=row["status_by_execution_id"]
            if isinstance(row["status_by_execution_id"], dict)
            else json.loads(row["status_by_execution_id"])
            if row["status_by_execution_id"]
            else None,
        )

    def list(
        self,
        status: Optional[BenchmarkRunStatus] = None,
        created_by: Optional[str] = None,
        agent_server_url: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[BenchmarkRunResponse]:
        """List benchmark runs with optional filtering and score aggregation.

        This method queries only the ocean_benchmark_runs table.
        For backward compatibility with legacy data, use the benchmarking service's
        LegacyBenchmarkRunQueries instead.

        Args:
            status: Filter by benchmark run status
            created_by: Filter by creator username (metadata->>'username')
            agent_server_url: Filter by agent server URL
            limit: Maximum number of results to return
            offset: Number of results to skip

        Returns:
            List of BenchmarkRunResponse objects with programmatic scores
        """
        where_conditions = []
        params = []

        if status:
            where_conditions.append("br.status = %s")
            params.append(status.value)

        if created_by:
            where_conditions.append("br.metadata->>'username' = %s")
            params.append(created_by)

        if agent_server_url:
            where_conditions.append("br.agent_server_url = %s")
            params.append(agent_server_url)

        where_clause = ""
        if where_conditions:
            where_clause = "WHERE " + " AND ".join(where_conditions)

        # Build score aggregation CTEs
        cte_sql, score_columns = build_benchmark_run_score_query(
            include_task_breakdown=False
        )

        # Query ocean_benchmark_runs table only
        query = f"""
        WITH {cte_sql}
        SELECT
            br.run_id,
            br.task_runs,
            br.agent_server_url,
            br.description,
            br.agent_commit_id,
            br.api_url,
            br.created_at,
            br.updated_at,
            br.metadata,
            br.status,
            br.status_by_execution_id,
            {score_columns}
        FROM ocean_benchmark_runs br
        LEFT JOIN overall_stats os ON br.run_id = os.benchmark_run_id
        LEFT JOIN verification_stats vs ON br.run_id = vs.benchmark_run_id
        {where_clause}
        GROUP BY br.run_id, br.task_runs, br.agent_server_url, br.description,
                 br.agent_commit_id, br.api_url, br.created_at, br.updated_at,
                 br.metadata, br.status, br.status_by_execution_id,
                 os.overall_avg_score
        ORDER BY br.created_at DESC
        LIMIT %s OFFSET %s
        """

        params.extend([limit, offset])
        result = self.db.execute(query, params)

        runs = []
        for row in result:
            # Parse task_runs to calculate statistics
            task_runs_dict = (
                row["task_runs"]
                if isinstance(row["task_runs"], dict)
                else json.loads(row["task_runs"])
                if row["task_runs"]
                else {}
            )

            # Parse status_by_execution_id
            status_by_execution_id = (
                row["status_by_execution_id"]
                if isinstance(row["status_by_execution_id"], dict)
                else json.loads(row["status_by_execution_id"])
                if row["status_by_execution_id"]
                else {}
            )

            # Calculate total_executions from task_runs (sum of task_repeat_count)
            total_executions = sum(
                task_run.get("task_repeat_count", 0)
                for task_run in task_runs_dict.values()
                if isinstance(task_run, dict)
            )

            # Calculate execution_summary as map of ExecutionStatus to count
            execution_summary = {status: 0 for status in ExecutionStatus}
            if status_by_execution_id:
                for status_val in status_by_execution_id.values():
                    try:
                        status_enum = ExecutionStatus(status_val)
                        execution_summary[status_enum] += 1
                    except ValueError:
                        # Skip unknown status values
                        pass

            # Calculate completion percentage
            completion_pct = None
            if total_executions > 0:
                terminal_count = sum(
                    count
                    for status, count in execution_summary.items()
                    if status.is_terminal
                )
                completion_pct = (terminal_count / total_executions) * 100

            # Parse score statistics
            # If there are no valid verifications, set all score fields to None
            avg_programmatic_score = row.get("avg_programmatic_score")
            score_stats_by_type = None

            if avg_programmatic_score is not None and row.get("score_stats_by_type"):
                score_stats_raw = (
                    row["score_stats_by_type"]
                    if isinstance(row["score_stats_by_type"], dict)
                    else json.loads(row["score_stats_by_type"])
                )
                if score_stats_raw:
                    score_stats_by_type = {
                        type_name: ScoreStats(**stats)
                        for type_name, stats in score_stats_raw.items()
                    }

            runs.append(
                BenchmarkRunResponse(
                    benchmark_run_id=row["run_id"],
                    task_runs=task_runs_dict,
                    agent_server_url=row.get("agent_server_url"),
                    description=row.get("description"),
                    agent_commit_id=row["agent_commit_id"],
                    api_url=row["api_url"],
                    created_at=row["created_at"].isoformat()
                    if row["created_at"]
                    else None,
                    updated_at=row["updated_at"].isoformat()
                    if row["updated_at"]
                    else None,
                    metadata=row["metadata"]
                    if isinstance(row["metadata"], dict)
                    else json.loads(row["metadata"])
                    if row["metadata"]
                    else {},
                    status=BenchmarkRunStatus(row["status"]) if row["status"] else None,
                    status_by_execution_id=status_by_execution_id,
                    completion_percentage=completion_pct,
                    total_executions=total_executions,
                    execution_summary=execution_summary,
                    avg_programmatic_score=avg_programmatic_score,
                    score_stats_by_type=score_stats_by_type,
                )
            )

        return runs

    def create(self, benchmark_run: BenchmarkRun) -> Optional[BenchmarkRun]:
        """Create a new benchmark run record and return the created object."""
        query = """
        INSERT INTO ocean_benchmark_runs (
            run_id,
            task_runs,
            agent_server_url,
            description,
            agent_commit_id,
            api_url,
            created_at,
            updated_at,
            metadata,
            status,
            status_by_execution_id
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (run_id) DO NOTHING
        RETURNING *
        """

        # Default status to PENDING if not provided
        status = (
            benchmark_run.status if benchmark_run.status else BenchmarkRunStatus.RUNNING
        )

        params = (
            benchmark_run.benchmark_run_id,
            json.dumps(benchmark_run.model_dump()["task_runs"]),
            benchmark_run.agent_server_url,
            benchmark_run.description,
            benchmark_run.agent_commit_id,
            benchmark_run.api_url,
            datetime.now(),  # created_at - set automatically
            datetime.now(),  # updated_at - set automatically
            json.dumps(benchmark_run.metadata) if benchmark_run.metadata else None,
            status,  # str, Enum serializes as string automatically
            json.dumps(benchmark_run.model_dump()["status_by_execution_id"])
            if benchmark_run.status_by_execution_id
            else None,
        )

        try:
            result = self.db.execute(query, params)
            if not result:
                return None

            row = result[0]
            return BenchmarkRun(
                benchmark_run_id=row["run_id"],
                task_runs=row["task_runs"]
                if isinstance(row["task_runs"], dict)
                else json.loads(row["task_runs"])
                if row["task_runs"]
                else {},
                agent_server_url=row.get("agent_server_url"),
                description=row.get("description"),
                agent_commit_id=row["agent_commit_id"],
                api_url=row["api_url"],
                created_at=row["created_at"].isoformat() if row["created_at"] else None,
                updated_at=row["updated_at"].isoformat() if row["updated_at"] else None,
                metadata=row["metadata"]
                if isinstance(row["metadata"], dict)
                else json.loads(row["metadata"])
                if row["metadata"]
                else {},
                status=row["status"],
                status_by_execution_id=row["status_by_execution_id"]
                if isinstance(row["status_by_execution_id"], dict)
                else json.loads(row["status_by_execution_id"])
                if row["status_by_execution_id"]
                else None,
            )
        except Exception as e:
            print(f"Error creating benchmark run: {e}")
            print(f"Benchmark run ID: {benchmark_run.benchmark_run_id}")
            print(
                f"Task runs count: {len(benchmark_run.task_runs) if benchmark_run.task_runs else 0}"
            )
            import traceback

            traceback.print_exc()
            return None

    def _calculate_overall_status_from_executions(
        self, execution_statuses: dict[str, ExecutionStatus]
    ) -> Optional[BenchmarkRunStatus]:
        """
        Calculate overall benchmark run status from execution statuses.

        Returns:
            ANALYSING if any execution is analyzing
            COMPLETED if all executions are in terminal states
            None otherwise
        """
        if not execution_statuses:
            return None

        # Check if any executions are ANALYSING
        any_analysing = any(
            ExecutionStatus(status) == ExecutionStatus.ANALYSING
            for status in execution_statuses.values()
        )
        if any_analysing:
            return BenchmarkRunStatus.ANALYSING

        # Check if all executions are in terminal states
        all_terminal = all(
            ExecutionStatus(status).is_terminal
            for status in execution_statuses.values()
        )
        if all_terminal:
            # The benchmark run is COMPLETED regardless of individual execution outcomes
            # The execution-level statuses tell us which tasks succeeded/failed
            # FAILED overall status is only for infrastructure/launch failures
            return BenchmarkRunStatus.COMPLETED

        return None

    def _prepare_execution_status_update(
        self,
        benchmark_run_id: str,
        execution_statuses: dict[str, ExecutionStatus],
        overall_status: Optional[BenchmarkRunStatus],
    ) -> Tuple[List[str], list, Optional[BenchmarkRunStatus]]:
        """
        Prepare SQL update fragments for execution statuses.

        Returns:
            Tuple of (update_clauses, params, calculated_overall_status)
        """
        # Verify benchmark run exists
        current_run = self.get_by_id(benchmark_run_id)
        if not current_run:
            print(f"Benchmark run not found: {benchmark_run_id}")
            return [], [], None

        # Use PostgreSQL's || operator for atomic JSONB merge
        # Convert enum values to strings for JSON serialization
        updates = [
            "status_by_execution_id = COALESCE(status_by_execution_id, '{}'::jsonb) || %s::jsonb"
        ]
        params = [json.dumps({k: v.value for k, v in execution_statuses.items()})]

        # Auto-calculate overall status if not explicitly provided
        if overall_status is None:
            # Merge current and new statuses to calculate overall status
            merged_statuses = dict(current_run.status_by_execution_id or {})
            merged_statuses.update(execution_statuses)
            overall_status = self._calculate_overall_status_from_executions(
                merged_statuses
            )

        return updates, params, overall_status

    def update_status(
        self,
        benchmark_run_id: str,
        overall_status: Optional[BenchmarkRunStatus] = None,
        execution_statuses: Optional[dict[str, ExecutionStatus]] = None,
    ) -> bool:
        """Update benchmark run status(es).

        .. deprecated:: 2025-01
            This method is deprecated and will be removed in a future version.
            Use the unified StatusManager instead:

            - For execution status updates: ocean.status.update_execution_status()
            - For bulk updates: ocean.status.bulk_update_execution_status()
            - For run status only: ocean.status.update_benchmark_run_status()

            The new StatusManager ensures dual-write consistency between
            executions.status and ocean_benchmark_runs.status_by_execution_id.

        Automatically derives overall benchmark status from execution statuses:
        - ANALYSING: When any execution is in ANALYSING status
        - COMPLETED: When all executions reach terminal states

        The benchmark run is considered COMPLETED if all tasks finished running,
        regardless of individual task outcomes. FAILED overall status is only for
        infrastructure/launch failures.

        Args:
            benchmark_run_id: The benchmark run ID to update
            overall_status: Overall benchmark run status (optional, auto-calculated if omitted)
            execution_statuses: Dict of execution_id -> ExecutionStatus (optional, merged with existing)

        Returns:
            True if update successful, False otherwise
        """
        warnings.warn(
            "benchmark_runs.update_status() is deprecated and will be REMOVED in version 2025.2. "
            "Use ocean.status instead for dual-write consistency:\n"
            "  - Single execution: ocean.status.update_execution_status(exec_id, status, benchmark_run_id)\n"
            "  - Multiple executions: ocean.status.bulk_update_execution_status(run_id, {...})\n"
            "  - Run status only: ocean.status.update_benchmark_run_status(run_id, status)\n"
            "See StatusManager documentation for details.",
            DeprecationWarning,
            stacklevel=2,
        )
        updates = []
        params = []

        # Handle execution status updates with atomic JSONB merge
        if execution_statuses is not None:
            exec_updates, exec_params, calculated_status = (
                self._prepare_execution_status_update(
                    benchmark_run_id, execution_statuses, overall_status
                )
            )
            if not exec_updates:
                return False  # Benchmark run not found

            updates.extend(exec_updates)
            params.extend(exec_params)
            overall_status = calculated_status

        # Add overall status update if provided or calculated
        if overall_status is not None:
            updates.append("status = %s")
            params.append(overall_status)

        # Nothing to update
        if not updates:
            return True

        # Add updated_at timestamp and benchmark_run_id
        updates.append("updated_at = %s")
        params.append(datetime.now())
        params.append(benchmark_run_id)

        # Execute update query
        query = f"""
        UPDATE ocean_benchmark_runs
        SET {", ".join(updates)}
        WHERE run_id = %s
        """

        try:
            self.db.execute(query, params)
            return True
        except Exception as e:
            print(f"Error updating benchmark run status: {e}")
            return False

    def delete(self, benchmark_run_id: str) -> bool:
        """Delete a benchmark run."""
        query = "DELETE FROM ocean_benchmark_runs WHERE run_id = %s"

        try:
            self.db.execute(query, (benchmark_run_id,))
            return True
        except Exception as e:
            print(f"Error deleting benchmark run: {e}")
            return False

    def get_recent_runs(self, limit: int = 10) -> List[BenchmarkRunResponse]:
        """Get recent benchmark runs."""
        return self.list(limit=limit)

    def get_running_runs(self) -> List[BenchmarkRunResponse]:
        """Get all currently running benchmark runs."""
        return self.list(status=BenchmarkRunStatus.RUNNING, limit=100)

    def get_completed_runs(self, limit: int = 20) -> List[BenchmarkRunResponse]:
        """Get completed benchmark runs."""
        return self.list(status=BenchmarkRunStatus.COMPLETED, limit=limit)

    def get_distinct_creators(self) -> List[str]:
        """Get list of distinct creators from benchmark runs metadata.

        Queries only the ocean_benchmark_runs table.
        For backward compatibility with legacy data, use the benchmarking service's
        LegacyBenchmarkRunQueries instead.

        Note: This query performs a DISTINCT on a JSONB field extraction. An expression
        index on (metadata->>'username') has been added via Alembic migration 007 to
        optimize this query.

        See: alembic/versions/007_add_metadata_username_index_to_benchmark_runs.py

        Returns:
            List of unique usernames who have created benchmark runs.
        """
        query = """
        SELECT DISTINCT metadata->>'username' as created_by
        FROM ocean_benchmark_runs
        WHERE metadata->>'username' IS NOT NULL
        ORDER BY created_by
        """

        try:
            result = self.db.execute(query)
            return [row["created_by"] for row in result if row["created_by"]]
        except Exception as e:
            print(f"Error getting distinct creators: {e}")
            return []

    def get_distinct_agent_server_urls(self) -> List[str]:
        """Get list of distinct agent server URLs from benchmark runs.

        Queries only the ocean_benchmark_runs table.
        For backward compatibility with legacy data, use the benchmarking service's
        LegacyBenchmarkRunQueries instead.

        Note: This query uses the agent_server_url column which has an index added
        via Alembic migration 005 to optimize this query.

        See: alembic/versions/005_add_agent_server_url_and_description_to_benchmark_runs.py

        Returns:
            List of unique agent server URLs from benchmark runs.
        """
        query = """
        SELECT DISTINCT agent_server_url
        FROM ocean_benchmark_runs
        WHERE agent_server_url IS NOT NULL
        ORDER BY agent_server_url
        """

        try:
            result = self.db.execute(query)
            return [
                row["agent_server_url"] for row in result if row["agent_server_url"]
            ]
        except Exception as e:
            print(f"Error getting distinct agent server URLs: {e}")
            return []
