"""
Legacy benchmark run queries that include union logic with old benchmark_runs table.

This module provides backward compatibility by querying both ocean_benchmark_runs (new)
and benchmark_runs (legacy) tables. This union logic was moved from fundamental-ocean
to keep it separate from the core ocean data model.

IMPORTANT: This is temporary code for backward compatibility. Once all legacy data
is migrated, this module should be removed.
"""

import json
import logging
from typing import List, Optional

from fundamental_ocean import Ocean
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

logger = logging.getLogger(__name__)


class LegacyBenchmarkRunQueries:
    """Queries for benchmark runs that include legacy table compatibility."""

    def __init__(self, ocean: Ocean):
        """Initialize with Ocean instance."""
        self.ocean = ocean

    def get_by_id_with_legacy(
        self, benchmark_run_id: str
    ) -> Optional[BenchmarkRunResponse]:
        """
        Get a benchmark run by ID, checking both new and legacy tables.

        This method queries both ocean_benchmark_runs (new) and benchmark_runs (legacy) tables
        using a UNION to provide backward compatibility with old data.
        """
        # Query 1: Get benchmark run with run-level scores
        cte_sql, score_columns = build_benchmark_run_score_query(
            include_task_breakdown=False
        )

        # Try both tables - new and legacy
        query = f"""
        WITH {cte_sql},
        unified_run AS (
            -- New ocean_benchmark_runs table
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
                br.status_by_execution_id
            FROM ocean_benchmark_runs br
            WHERE br.run_id = %s

            UNION ALL

            -- Legacy benchmark_runs table - map to new format
            SELECT
                legacy.run_id,
                '{{}}'::jsonb as task_runs,
                legacy.api_url as agent_server_url,
                NULL as description,
                legacy.agent_commit_id,
                legacy.api_url,
                legacy.created_at,
                legacy.created_at as updated_at,
                legacy.metadata,
                CASE
                    WHEN legacy.fully_complete = true THEN 'completed'
                    ELSE 'running'
                END as status,
                '{{}}'::jsonb as status_by_execution_id
            FROM benchmark_runs legacy
            WHERE legacy.run_id = %s
            -- Only include if not in ocean_benchmark_runs
            AND NOT EXISTS (
                SELECT 1 FROM ocean_benchmark_runs obr WHERE obr.run_id = legacy.run_id
            )
        )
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
        FROM unified_run br
        LEFT JOIN overall_stats os ON br.run_id = os.benchmark_run_id
        LEFT JOIN verification_stats vs ON br.run_id = vs.benchmark_run_id
        GROUP BY br.run_id, br.task_runs, br.agent_server_url, br.description,
                 br.agent_commit_id, br.api_url, br.created_at, br.updated_at,
                 br.metadata, br.status, br.status_by_execution_id,
                 os.overall_avg_score
        """

        result = self.ocean.db.execute(query, (benchmark_run_id, benchmark_run_id))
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
            task_score_result = self.ocean.db.execute(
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

    def list_with_legacy(
        self,
        status: Optional[BenchmarkRunStatus] = None,
        created_by: Optional[str] = None,
        agent_server_url: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[BenchmarkRunResponse]:
        """
        List benchmark runs with optional filtering, including legacy table data.

        This method queries both ocean_benchmark_runs (new) and benchmark_runs (legacy) tables,
        merging results to provide a complete view of all benchmark runs.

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

        # Query combines both ocean_benchmark_runs (new) and benchmark_runs (legacy) tables
        # The legacy table has a different schema, so we map it to match the new format
        query = f"""
        WITH {cte_sql},
        unified_runs AS (
            -- New ocean_benchmark_runs table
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
                br.status_by_execution_id
            FROM ocean_benchmark_runs br

            UNION ALL

            -- Legacy benchmark_runs table - map to new format
            SELECT
                legacy.run_id,
                '{{}}'::jsonb as task_runs,  -- Empty JSONB object for legacy runs
                legacy.api_url as agent_server_url,
                NULL as description,
                legacy.agent_commit_id,
                legacy.api_url,
                legacy.created_at,
                legacy.created_at as updated_at,
                legacy.metadata,
                -- Map legacy completion status to new status enum
                CASE
                    WHEN legacy.fully_complete = true THEN 'completed'
                    ELSE 'running'
                END as status,
                '{{}}'::jsonb as status_by_execution_id
            FROM benchmark_runs legacy
            -- Only include legacy runs not in ocean_benchmark_runs
            WHERE NOT EXISTS (
                SELECT 1 FROM ocean_benchmark_runs obr WHERE obr.run_id = legacy.run_id
            )
        )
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
        FROM unified_runs br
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
        result = self.ocean.db.execute(query, params)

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

    def get_distinct_creators_with_legacy(self) -> List[str]:
        """
        Get list of distinct creators from benchmark runs metadata, including legacy data.

        Queries both ocean_benchmark_runs (new) and benchmark_runs (legacy) tables.

        Returns:
            List of unique usernames who have created benchmark runs.
        """
        query = """
        SELECT DISTINCT created_by
        FROM (
            SELECT metadata->>'username' as created_by
            FROM ocean_benchmark_runs
            WHERE metadata->>'username' IS NOT NULL

            UNION

            SELECT metadata->>'username' as created_by
            FROM benchmark_runs
            WHERE metadata->>'username' IS NOT NULL
        ) combined
        ORDER BY created_by
        """

        try:
            result = self.ocean.db.execute(query)
            return [row["created_by"] for row in result if row["created_by"]]
        except Exception as e:
            logger.error(f"Error getting distinct creators: {e}")
            return []

    def get_distinct_agent_server_urls_with_legacy(self) -> List[str]:
        """
        Get list of distinct agent server URLs from benchmark runs, including legacy data.

        Queries both ocean_benchmark_runs (new) and benchmark_runs (legacy) tables.

        Returns:
            List of unique agent server URLs from benchmark runs.
        """
        query = """
        SELECT DISTINCT agent_server_url
        FROM (
            SELECT agent_server_url
            FROM ocean_benchmark_runs
            WHERE agent_server_url IS NOT NULL

            UNION

            SELECT api_url as agent_server_url
            FROM benchmark_runs
            WHERE api_url IS NOT NULL
        ) combined
        ORDER BY agent_server_url
        """

        try:
            result = self.ocean.db.execute(query)
            return [
                row["agent_server_url"] for row in result if row["agent_server_url"]
            ]
        except Exception as e:
            logger.error(f"Error getting distinct agent server URLs: {e}")
            return []
