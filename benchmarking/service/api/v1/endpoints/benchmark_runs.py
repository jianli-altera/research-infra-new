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
    AgentServerUrlsListResponse,
    BenchmarkRunBase,
    BenchmarkRunDetail,
    BenchmarkRunListResponse,
    CreatorsListResponse,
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
    created_by: Optional[str] = Query(None, description="Filter by creator username"),
    agent_server_url: Optional[str] = Query(None, description="Filter by agent server URL"),
):
    """
    List all benchmark runs with pagination.

    Returns a paginated list of benchmark runs from the Ocean data lake.
    Supports filtering by status, creator, agent server URL, and pagination using page/page_size query parameters.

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
            # Query benchmark runs using Ocean SDK with filtering at database level
            runs = ocean.benchmark_runs.list(
                status=status,
                created_by=created_by,
                agent_server_url=agent_server_url,
                limit=page_size + 1,  # Get one extra to check has_more
                offset=offset
            )

            # Check if there are more results
            has_more = len(runs) > page_size
            if has_more:
                runs = runs[:page_size]  # Remove the extra item

            # Transform to response model
            run_items = []
            for run in runs:
                run_items.append(
                    BenchmarkRunBase(
                        benchmark_run_id=run.benchmark_run_id,
                        status=run.status.value if run.status else "unknown",
                        created_at=run.created_at,
                        updated_at=run.updated_at,
                        agent_commit_id=run.agent_commit_id,
                        description=run.description,
                        created_by=_extract_created_by(run.metadata or {}),
                        total_executions=run.total_executions or 0,
                        execution_summary=run.execution_summary or {},
                    )
                )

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


@router.get("/creators", response_model=CreatorsListResponse)
async def list_creators() -> CreatorsListResponse:
    """
    Get list of distinct creators who have created benchmark runs.

    Returns a list of unique usernames extracted from benchmark run metadata.
    Useful for populating filter dropdowns in the UI.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Collection endpoint for aggregated data
    - Returns 200 with list of creators
    """
    try:
        with Ocean() as ocean:
            creators = ocean.benchmark_runs.get_distinct_creators()
            return CreatorsListResponse(creators=creators)

    except Exception as e:
        logger.error(f"Error listing creators: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to list creators", "detail": str(e)},
        )


@router.get("/agent-server-urls", response_model=AgentServerUrlsListResponse)
async def list_agent_server_urls() -> AgentServerUrlsListResponse:
    """
    Get list of distinct agent server URLs from benchmark runs.

    Returns a list of unique agent server URLs from benchmark runs.
    Useful for populating filter dropdowns in the UI.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Collection endpoint for aggregated data
    - Returns 200 with list of agent server URLs
    """
    try:
        with Ocean() as ocean:
            agent_server_urls = ocean.benchmark_runs.get_distinct_agent_server_urls()
            return AgentServerUrlsListResponse(agent_server_urls=agent_server_urls)

    except Exception as e:
        logger.error(f"Error listing agent server URLs: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to list agent server URLs", "detail": str(e)},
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

            # Handle CSV format
            if format and format.lower() == "csv":
                return _generate_csv_response(run, benchmark_run_id, run.execution_summary or {})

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
                created_by=_extract_created_by(run.metadata or {}),
                task_runs=run.task_runs or {},
                metadata=run.metadata or {},
                status_by_execution_id=run.status_by_execution_id,
                total_executions=run.total_executions or 0,
                execution_summary=run.execution_summary or {},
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


def _extract_created_by(metadata: dict) -> Optional[str]:
    """Extract username from metadata.

    Looks for 'username' key in metadata.
    """
    if not metadata:
        return None
    return metadata.get("username")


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
