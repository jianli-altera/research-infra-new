"""Benchmark run endpoints - CRUD operations for benchmark runs.

This module contains all REST API endpoints for benchmark run management:
- GET /v1/benchmark-runs - List runs with pagination
- GET /v1/benchmark-runs/{id} - Get run details
- POST /v1/benchmark-runs - Create new run (TODO)
- DELETE /v1/benchmark-runs/{id} - Cancel/delete run (TODO)

Design principles:
- Each endpoint handles ONE operation (Single Responsibility)
- Use Ocean SDK exclusively for data access
- Return appropriate HTTP status codes (200, 201, 404, 500)
- Support multiple formats (JSON, CSV) where appropriate
"""

import csv
import io
import logging
from typing import Optional

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse, StreamingResponse
from fundamental_ocean import Ocean

from benchmarking.service.api.v1.models import (
    BenchmarkRunDetail,
    BenchmarkRunListItem,
    BenchmarkRunListResponse,
)

logger = logging.getLogger(__name__)

# Router for benchmark run endpoints
# Prefix is applied here, then included in main router
router = APIRouter()


# ============================================================================
# READ Operations
# ============================================================================


@router.get("", response_model=BenchmarkRunListResponse)
async def list_benchmark_runs(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status: Optional[str] = Query(None, description="Filter by status"),
):
    """
    List all benchmark runs with pagination.

    Returns a paginated list of benchmark runs from the Ocean data lake.
    Supports filtering by status and pagination using page/page_size query parameters.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Plural noun for collection (/benchmark-runs)
    - Lowercase with hyphens for multi-word paths
    - Query parameters for filtering and pagination
    - Returns appropriate HTTP status codes (200 for success)
    """
    try:
        # Calculate offset from page number
        offset = (page - 1) * page_size

        with Ocean() as ocean:
            # Query benchmark runs using Ocean SDK
            runs = ocean.benchmark_runs.list(
                status=status, limit=page_size + 1, offset=offset  # Get one extra to check has_more
            )

            # Check if there are more results
            has_more = len(runs) > page_size
            if has_more:
                runs = runs[:page_size]  # Remove the extra item

            # Transform to response model
            run_items = [
                BenchmarkRunListItem(
                    benchmark_run_id=run.benchmark_run_id,
                    status=run.status.value if run.status else "unknown",
                    created_at=run.created_at,
                    updated_at=run.updated_at,
                    agent_commit_id=run.agent_commit_id,
                    description=run.description,
                    completion_percentage=run.completion_percentage,
                    execution_summary=run.execution_summary,
                )
                for run in runs
            ]

            # Calculate total (approximation based on current page)
            # For exact total, we'd need a separate count query
            total = offset + len(run_items) + (1 if has_more else 0)

            return BenchmarkRunListResponse(
                runs=run_items,
                total=total,
                page=page,
                page_size=page_size,
                has_more=has_more,
            )

    except Exception as e:
        logger.error(f"Error listing benchmark runs: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to list benchmark runs", "detail": str(e)},
        )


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

            # Calculate execution summary
            execution_summary = _calculate_execution_summary(run)
            completion_pct = _calculate_completion_percentage(execution_summary)

            # Handle CSV format
            if format and format.lower() == "csv":
                return _generate_csv_response(run, benchmark_run_id, execution_summary)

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
                task_runs=run.task_runs or {},
                metadata=run.metadata or {},
                status_by_execution_id=run.status_by_execution_id,
                completion_percentage=completion_pct,
                execution_summary=execution_summary,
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


# ============================================================================
# CREATE Operations (TODO)
# ============================================================================

# @router.post("", status_code=201)
# async def create_benchmark_run(request: CreateBenchmarkRunRequest):
#     """
#     Create a new benchmark run.
#
#     **Implementation notes:**
#     - Validate request body
#     - Generate unique benchmark_run_id
#     - Create record in Ocean
#     - Return 201 Created with Location header
#     - Return created resource in response body
#     """
#     pass


# ============================================================================
# DELETE Operations (TODO)
# ============================================================================

# @router.delete("/{benchmark_run_id}", status_code=204)
# async def cancel_benchmark_run(benchmark_run_id: str):
#     """
#     Cancel/delete a benchmark run.
#
#     **Implementation notes:**
#     - Check if run exists (404 if not)
#     - Check if run can be cancelled (400 if completed)
#     - Cancel all spawned Modal functions
#     - Update status in Ocean
#     - Return 204 No Content on success
#     """
#     pass


# ============================================================================
# Helper Functions
# ============================================================================


def _calculate_execution_summary(run) -> dict:
    """Calculate execution summary statistics from task runs."""
    total_tasks = len(run.task_runs) if run.task_runs else 0
    completed_tasks = 0
    failed_tasks = 0

    if run.task_runs:
        for task_id, task_data in run.task_runs.items():
            if isinstance(task_data, dict):
                task_status = task_data.get("status")
                if task_status == "completed":
                    completed_tasks += 1
                elif task_status == "failed":
                    failed_tasks += 1

    return {
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "failed_tasks": failed_tasks,
    }


def _calculate_completion_percentage(execution_summary: dict) -> Optional[float]:
    """Calculate completion percentage from execution summary."""
    total = execution_summary.get("total_tasks", 0)
    if total > 0:
        completed = execution_summary.get("completed_tasks", 0)
        return (completed / total) * 100
    return None


def _generate_csv_response(run, benchmark_run_id: str, execution_summary: dict):
    """Generate CSV response for benchmark run details."""
    try:
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output)

        # Write header
        writer.writerow(
            [
                "benchmark_run_id",
                "task_id",
                "status",
                "execution_id",
                "trial_number",
                "created_at",
                "updated_at",
                "agent_commit_id",
            ]
        )

        # Write task rows
        if run.task_runs:
            for task_id, task_data in run.task_runs.items():
                if isinstance(task_data, dict):
                    writer.writerow(
                        [
                            benchmark_run_id,
                            task_id,
                            task_data.get("status", ""),
                            task_data.get("execution_id", ""),
                            task_data.get("trial_number", ""),
                            run.created_at or "",
                            run.updated_at or "",
                            run.agent_commit_id or "",
                        ]
                    )

        # Prepare streaming response
        output.seek(0)
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=benchmark_run_{benchmark_run_id}.csv"
            },
        )

    except Exception as e:
        logger.error(f"Error generating CSV: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to generate CSV", "detail": str(e)},
        )
