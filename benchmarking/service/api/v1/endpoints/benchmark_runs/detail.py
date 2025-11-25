"""Single benchmark run detail endpoint."""

import logging
from typing import Optional, Dict, List
from collections import Counter, defaultdict

from fastapi import APIRouter, Header, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, ValidationError
from fundamental_ocean import Ocean
from fundamental_ocean.models import BenchmarkRunStatus, ExecutionStatus

from benchmarking.service.api.v1.models import BenchmarkRunDetail
from benchmarking.service.auth import require_auth, AuthenticationError
from benchmarking.service.legacy_benchmark_queries import LegacyBenchmarkRunQueries
from .csv_export import generate_benchmark_run_csv
from .helpers import extract_created_by, compute_missing_execution_status

logger = logging.getLogger(__name__)

router = APIRouter()

# Constants
MAX_EXECUTIONS_QUERY_LIMIT = (
    10000  # Maximum number of executions to fetch in a single query
)


# Pydantic models for type safety
class ExecutionResponse(BaseModel):
    """Minimal execution response from Ocean query."""

    execution_id: Optional[str] = None
    id: Optional[str] = None  # Fallback field name
    task_id: Optional[str] = None
    status: Optional[str] = None  # Real-time execution status

    @property
    def exec_id(self) -> Optional[str]:
        """Get execution ID from either field."""
        return self.execution_id or self.id


class TaskExecutionData(BaseModel):
    """Efficient data structure for task execution aggregation."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    statuses: List[str]
    summary: Dict[str, int]
    total_count: int


def compute_task_status(executions_statuses: list[str]) -> str:
    """
    Compute overall task status from a list of execution statuses.

    Priority order:
    1. If any execution is running -> "running"
    2. If any execution failed -> "failed"
    3. If any execution is agent_failed -> "agent_failed"
    4. If any execution is verification_failed -> "verification_failed"
    5. If all executions completed -> "completed"
    6. If all executions cancelled -> "cancelled"
    7. Otherwise -> "partial" or "unknown"
    """
    if not executions_statuses:
        return "unknown"

    status_set = set(executions_statuses)

    # Check for running executions first
    running_statuses = {
        ExecutionStatus.AGENT_RUNNING.value,
        ExecutionStatus.VERIFYING.value,
        ExecutionStatus.ANALYSING.value,
    }
    if any(status in status_set for status in running_statuses):
        return "running"

    # Check for failures
    if ExecutionStatus.AGENT_FAILED.value in status_set:
        return ExecutionStatus.AGENT_FAILED.value
    if ExecutionStatus.VERIFICATION_FAILED.value in status_set:
        return ExecutionStatus.VERIFICATION_FAILED.value

    # If all completed, return completed
    if status_set == {ExecutionStatus.COMPLETED.value}:
        return ExecutionStatus.COMPLETED.value

    # If all cancelled, return cancelled
    if status_set == {ExecutionStatus.CANCELLED.value}:
        return ExecutionStatus.CANCELLED.value

    # If all not_started, return not_started
    if status_set == {ExecutionStatus.NOT_STARTED.value}:
        return ExecutionStatus.NOT_STARTED.value

    # Mixed statuses
    if ExecutionStatus.COMPLETED.value in status_set and len(status_set) > 1:
        return "partial"
    if ExecutionStatus.CANCELLED.value in status_set and len(status_set) > 1:
        return "partial"

    return "unknown"


def fetch_and_aggregate_executions(
    ocean: Ocean, benchmark_run_id: str, run
) -> Dict[str, TaskExecutionData]:
    """
    Fetch all executions for a benchmark run and aggregate by task.

    Args:
        ocean: Ocean SDK instance
        benchmark_run_id: Benchmark run ID
        run: Benchmark run object from Ocean

    Returns:
        Dictionary mapping task_id to TaskExecutionData
    """
    task_execution_data: Dict[str, TaskExecutionData] = defaultdict(
        lambda: TaskExecutionData(statuses=[], summary={}, total_count=0)
    )

    try:
        all_executions = ocean.executions.query(
            benchmark_run_id=benchmark_run_id,
            include_fields=["execution_id", "task_id", "status"],
            limit=MAX_EXECUTIONS_QUERY_LIMIT,
        )
        logger.info(
            f"Fetched {len(all_executions)} executions for run {benchmark_run_id}"
        )

        if all_executions:
            matched_count = 0
            unmatched_executions = []

            for raw_execution in all_executions:
                try:
                    execution = ExecutionResponse.model_validate(
                        raw_execution
                        if isinstance(raw_execution, dict)
                        else raw_execution.model_dump()
                    )

                    exec_id = execution.exec_id
                    task_id = execution.task_id
                    # Use execution's current status (real-time) or fall back to cached status
                    status = execution.status or (
                        run.status_by_execution_id.get(exec_id)
                        if run.status_by_execution_id
                        else None
                    )

                    if exec_id and task_id and status:
                        task_execution_data[task_id].statuses.append(status)
                        task_execution_data[task_id].summary[status] = (
                            task_execution_data[task_id].summary.get(status, 0) + 1
                        )
                        task_execution_data[task_id].total_count += 1
                        matched_count += 1
                    elif exec_id and not task_id:
                        unmatched_executions.append(exec_id)

                except (ValidationError, AttributeError) as e:
                    logger.warning(f"Failed to parse execution: {e}")
                    continue

            total_executions_count = len(all_executions)
            logger.info(
                f"Matched {matched_count}/{total_executions_count} executions to tasks, "
                f"found {len(task_execution_data)} unique tasks"
            )

            if unmatched_executions:
                logger.warning(
                    f"Found {len(unmatched_executions)} executions without task_id: "
                    f"{unmatched_executions[:5]}{'...' if len(unmatched_executions) > 5 else ''}"
                )
        else:
            logger.warning(
                f"No executions or status data found for run {benchmark_run_id}"
            )

    except (ConnectionError, TimeoutError) as e:
        logger.error(
            f"Network error fetching executions for run {benchmark_run_id}: {e}"
        )
        # Return empty mapping - will fall back to task_repeat_count
    except Exception as e:
        logger.error(f"Unexpected error fetching executions: {e}", exc_info=True)
        raise  # Re-raise unexpected errors

    return task_execution_data


def compute_task_runs_with_status(
    run, task_execution_data: Dict[str, TaskExecutionData]
) -> Dict[str, Dict]:
    """
    Compute task-level statuses and execution summaries for all tasks.

    Args:
        run: Benchmark run object from Ocean
        task_execution_data: Aggregated execution data by task

    Returns:
        Dictionary mapping task_id to task run dict with status fields
    """
    task_runs_with_status = {}

    for task_id, task_run in run.task_runs.items():
        task_run_dict = (
            task_run if isinstance(task_run, dict) else task_run.model_dump()
        )

        # Get expected execution count
        expected_executions = task_run_dict.get("task_repeat_count", 0)

        # Get execution data for this task
        exec_data = task_execution_data.get(task_id)

        if exec_data and exec_data.total_count > 0:
            # We have execution data - use it
            execution_statuses = exec_data.statuses.copy()
            execution_summary = dict(exec_data.summary)
            accounted_count = exec_data.total_count

            # Handle missing executions (edge case: not started vs cancelled)
            missing_count = expected_executions - accounted_count
            if missing_count > 0:
                # Use helper to determine status of missing executions
                existing_cancelled = execution_summary.get("cancelled", 0)
                execution_status_enum, missing_summary = (
                    compute_missing_execution_status(
                        run.status, missing_count, existing_cancelled
                    )
                )
                execution_summary.update(missing_summary)
                execution_statuses.extend([execution_status_enum.value] * missing_count)

            # Compute aggregated task status
            task_status = compute_task_status(execution_statuses)

            task_run_dict["status"] = task_status
            task_run_dict["execution_summary"] = execution_summary
            task_run_dict["total_executions"] = len(execution_statuses)
        else:
            # No execution data found - all executions missing
            if expected_executions > 0:
                # Task was planned but executions not found
                # Use helper to determine status of missing executions
                execution_status_enum, missing_summary = (
                    compute_missing_execution_status(run.status, expected_executions, 0)
                )
                task_run_dict["status"] = execution_status_enum.value
                task_run_dict["execution_summary"] = missing_summary
                task_run_dict["total_executions"] = expected_executions
            else:
                # Task has no expected executions
                task_run_dict["status"] = "unknown"
                task_run_dict["execution_summary"] = {}
                task_run_dict["total_executions"] = 0

        task_runs_with_status[task_id] = task_run_dict

    return task_runs_with_status


def aggregate_run_level_execution_summary(
    task_runs_with_status: Dict[str, Dict],
) -> Dict[str, int]:
    """
    Aggregate execution summaries from all tasks to compute run-level summary.

    Args:
        task_runs_with_status: Dictionary of task runs with status fields

    Returns:
        Aggregated execution summary for the entire run
    """
    aggregated_execution_summary: Dict[str, int] = {}
    for task_run in task_runs_with_status.values():
        task_summary = task_run.get("execution_summary", {})
        for status, count in task_summary.items():
            aggregated_execution_summary[status] = (
                aggregated_execution_summary.get(status, 0) + count
            )
    return aggregated_execution_summary


@router.get("/{benchmark_run_id}", response_model=BenchmarkRunDetail)
async def get_benchmark_run(
    benchmark_run_id: str,
    format: Optional[str] = Query(None, description="Response format: json or csv"),
    authorization: Optional[str] = Header(None),
):
    """
    Get details of a specific benchmark run.

    Returns detailed information about a single benchmark run including all task runs,
    execution status, and metadata. Supports optional CSV download format.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Path parameter for resource ID
    - Optional query parameter for format (json/csv)
    - Returns 404 if resource not found
    - Returns 200 with resource data if found

    **Query Parameters:**
    - format: Optional response format ('json' or 'csv')
      - json (default): Returns structured JSON response
      - csv: Downloads data as CSV file
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        with Ocean() as ocean:
            # Query benchmark run by ID using legacy queries for backward compatibility
            legacy_queries = LegacyBenchmarkRunQueries(ocean)
            run = legacy_queries.get_by_id_with_legacy(benchmark_run_id)

            if not run:
                return JSONResponse(
                    status_code=404,
                    content={
                        "error": "Benchmark run not found",
                        "benchmark_run_id": benchmark_run_id,
                    },
                )

            # Handle CSV format
            if format and format.lower() == "csv":
                return generate_benchmark_run_csv(
                    run, benchmark_run_id, run.execution_summary or {}
                )

            # Compute task-level statuses and execution summaries
            task_runs_with_status = {}
            if run.task_runs:
                # Fetch and aggregate execution data by task
                task_execution_data = fetch_and_aggregate_executions(
                    ocean, benchmark_run_id, run
                )

                # Compute task-level statuses from execution data
                task_runs_with_status = compute_task_runs_with_status(
                    run, task_execution_data
                )

            # Aggregate run-level execution summary from task-level summaries
            aggregated_execution_summary = aggregate_run_level_execution_summary(
                task_runs_with_status
            )

            # Query summary analysis for this benchmark run
            # Summary analysis has benchmark_run_id set, but task_id and trace_ids are None
            summary_analysis = None
            try:
                analysis_result = ocean.analyses.get(
                    benchmark_run_id=benchmark_run_id, task_id=None, trace_ids=None
                )
                if analysis_result:
                    summary_analysis = analysis_result.analysis
            except Exception as e:
                logger.warning(
                    f"Failed to fetch analysis for run {benchmark_run_id}: {e}"
                )

            # Default JSON response
            detail = BenchmarkRunDetail(
                benchmark_run_id=run.benchmark_run_id,
                status=run.status.value if run.status else "unknown",
                created_at=run.created_at,
                updated_at=run.updated_at,
                agent_commit_id=run.agent_commit_id,
                agent_server_url=run.agent_server_url,
                api_url=run.api_url,
                description=run.description,
                created_by=extract_created_by(run.metadata or {}),
                task_runs=task_runs_with_status
                if task_runs_with_status
                else (run.task_runs or {}),
                metadata=run.metadata or {},
                status_by_execution_id=run.status_by_execution_id,
                total_executions=run.total_executions or 0,
                execution_summary=aggregated_execution_summary
                if aggregated_execution_summary
                else (run.execution_summary or {}),
                avg_programmatic_score=run.avg_programmatic_score,
                score_stats_by_type=run.score_stats_by_type,
                task_score_details=run.task_score_details,
                analysis=summary_analysis,
            )

            return detail

    except Exception as e:
        logger.error(
            f"Error getting benchmark run {benchmark_run_id}: {e}", exc_info=True
        )
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to get benchmark run", "detail": str(e)},
        )
