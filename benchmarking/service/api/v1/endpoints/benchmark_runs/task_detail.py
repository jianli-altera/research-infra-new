"""Task-specific detail endpoint within benchmark runs."""

import logging
from typing import Optional

from fastapi import APIRouter, Header, Query
from fastapi.responses import JSONResponse
from fundamental_ocean import Ocean

from benchmarking.service.api.v1.models import TaskExecutionDetail
from benchmarking.service.auth import AuthenticationError, require_auth
from benchmarking.service.db.legacy_benchmark_queries import LegacyBenchmarkRunQueries

from .csv_export import generate_task_execution_csv
from .helpers import calculate_execution_statistics

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/{benchmark_run_id}/{task_id}", response_model=TaskExecutionDetail)
async def get_benchmark_run_task(
    benchmark_run_id: str,
    task_id: str,
    format: Optional[str] = Query(None, description="Response format: json or csv"),
    include_verifications: bool = Query(
        True, description="Include verification details"
    ),
    include_trace: bool = Query(False, description="Include agent trace (large)"),
    authorization: Optional[str] = Header(None),
):
    """
    Get detailed execution information for a specific task in a benchmark run.

    Returns all execution attempts for a single task within a benchmark run,
    including verification results, timing information, and aggregated statistics.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Path parameters for resource hierarchy (run -> task)
    - Query parameters for response customization
    - Returns 404 if run or task not found
    - Returns 200 with detailed task execution data

    **Query Parameters:**
    - format: Optional response format ('json' or 'csv')
    - include_verifications: Include full verification details (default: true)
    - include_trace: Include agent trace with message history (default: false, can be large)
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        with Ocean() as ocean:
            # 1. Validate benchmark run exists and get context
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

            # 2. Validate task exists in this run
            if not run.task_runs or task_id not in run.task_runs:
                return JSONResponse(
                    status_code=404,
                    content={
                        "error": "Task not found in benchmark run",
                        "benchmark_run_id": benchmark_run_id,
                        "task_id": task_id,
                    },
                )

            # 3. Get task metadata from benchmark_test_cases
            # Use task_uuid if available (for historical accuracy), fallback to task_id
            task_run = run.task_runs[task_id]
            task_uuid = (
                task_run.get("task_uuid")
                if isinstance(task_run, dict)
                else getattr(task_run, "task_uuid", None)
            )

            if task_uuid:
                # Fetch by UUID to get the exact task version used at benchmark time
                task = ocean.tasks.get_by_uuid(task_uuid, include_inactive=True)
            else:
                # Fallback for old benchmark runs without UUID - include inactive tasks
                task = ocean.tasks.get(task_id, include_inactive=True)

            task_description = task.description if task else None
            task_tags = task.tags if task else None
            task_source = task.source if task else None

            # 4. Get task run configuration (task_run already fetched above)
            task_repeat_count = (
                task_run.get("task_repeat_count", 0)
                if isinstance(task_run, dict)
                else getattr(task_run, "task_repeat_count", 0)
            )
            verifier_repeat_counts = (
                task_run.get("verifier_repeat_counts_per_task_repeat", {})
                if isinstance(task_run, dict)
                else getattr(task_run, "verifier_repeat_counts_per_task_repeat", {})
            )

            # 5. Fetch all executions for this task
            # Note: Executions may be stored as "Task_35_run_1", "Task_35_run_2", etc.
            # We need to query for executions that start with the task_id
            executions = ocean.executions.query(
                benchmark_run_id=benchmark_run_id,
                task_id=task_id,
                limit=1000,  # Reasonable limit for task repeats
            )

            # 6. Filter out agent traces if not requested
            if not include_trace:
                for execution in executions:
                    if hasattr(execution, "agent_traces"):
                        execution.agent_traces = []

            # 7. Filter out verifications if not requested
            if not include_verifications:
                for execution in executions:
                    if hasattr(execution, "verifications"):
                        execution.verifications = []

            # 8. Calculate aggregated statistics
            stats = calculate_execution_statistics(
                executions, run, run.status_by_execution_id
            )

            # Handle CSV format
            if format and format.lower() == "csv":
                return generate_task_execution_csv(
                    benchmark_run_id, task_id, executions, run.agent_commit_id
                )

            # Query task-level analysis
            # Task analysis has benchmark_run_id and task_id set, but trace_ids is None
            task_analysis = None
            try:
                analysis_result = ocean.analyses.get(
                    benchmark_run_id=benchmark_run_id, task_id=task_id, trace_ids=None
                )
                if analysis_result:
                    task_analysis = analysis_result.analysis
            except Exception as e:
                logger.warning(
                    f"Failed to fetch analysis for task {task_id} in run {benchmark_run_id}: {e}"
                )

            # 9. Build response model
            detail = TaskExecutionDetail(
                benchmark_run_id=benchmark_run_id,
                task_id=task_id,
                task_description=task_description,
                task_tags=task_tags,
                task_source=task_source,
                task_repeat_count=task_repeat_count,
                verifier_repeat_counts=verifier_repeat_counts,
                executions=[
                    execution.model_dump()
                    if hasattr(execution, "model_dump")
                    else execution
                    for execution in executions
                ],
                execution_summary=stats["execution_summary"],
                avg_verification_score=stats["avg_score"],
                min_verification_score=stats["min_score"],
                max_verification_score=stats["max_score"],
                earliest_execution_start=stats["earliest_start"],
                latest_execution_end=stats["latest_end"],
                total_duration_ms=stats["total_duration"],
                agent_commit_id=run.agent_commit_id,
                agent_server_url=run.agent_server_url,
                analysis=task_analysis,
            )

            return detail

    except Exception as e:
        logger.error(
            f"Error getting task {task_id} for benchmark run {benchmark_run_id}: {e}",
            exc_info=True,
        )
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to get task execution details", "detail": str(e)},
        )
