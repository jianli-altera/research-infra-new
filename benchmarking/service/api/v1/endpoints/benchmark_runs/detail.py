"""Single benchmark run detail endpoint."""

import logging
from typing import Optional

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from fundamental_ocean import Ocean

from benchmarking.service.api.v1.models import BenchmarkRunDetail
from .csv_export import generate_benchmark_run_csv
from .helpers import extract_created_by

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/{benchmark_run_id}", response_model=BenchmarkRunDetail)
async def get_benchmark_run(
    benchmark_run_id: str,
    format: Optional[str] = Query(None, description="Response format: json or csv"),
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
    try:
        with Ocean() as ocean:
            # Query benchmark run by ID using Ocean SDK
            run = ocean.benchmark_runs.get_by_id(benchmark_run_id)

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
                return generate_benchmark_run_csv(run, benchmark_run_id, run.execution_summary or {})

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
                task_runs=run.task_runs or {},
                metadata=run.metadata or {},
                status_by_execution_id=run.status_by_execution_id,
                total_executions=run.total_executions or 0,
                execution_summary=run.execution_summary or {},
                avg_programmatic_score=run.avg_programmatic_score,
                score_stats_by_type=run.score_stats_by_type,
                task_score_details=run.task_score_details,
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
