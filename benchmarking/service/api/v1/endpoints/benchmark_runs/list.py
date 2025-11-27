"""List and collection endpoints for benchmark runs."""

import logging
from typing import Dict, List, Optional

from fastapi import APIRouter, Header, Query
from fastapi.responses import JSONResponse
from fundamental_ocean import Ocean
from fundamental_ocean.models import BenchmarkRunStatus

from benchmarking.service.api.v1.models import (
    AgentServerUrlsListResponse,
    BenchmarkRunBase,
    BenchmarkRunListResponse,
    CreatorsListResponse,
)
from benchmarking.service.auth import require_auth, AuthenticationError
from benchmarking.service.legacy_benchmark_queries import LegacyBenchmarkRunQueries
from .helpers import extract_created_by, compute_missing_execution_status

logger = logging.getLogger(__name__)

# Terminal statuses where execution_summary won't change anymore
TERMINAL_RUN_STATUSES = {
    BenchmarkRunStatus.COMPLETED,
    BenchmarkRunStatus.CANCELLED,
    BenchmarkRunStatus.FAILED,
    BenchmarkRunStatus.TIMEOUT,
}

router = APIRouter()


@router.get("/", response_model=BenchmarkRunListResponse)
async def list_benchmark_runs(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status: Optional[str] = Query(None, description="Filter by status"),
    created_by: Optional[str] = Query(None, description="Filter by creator username"),
    agent_server_url: Optional[str] = Query(
        None, description="Filter by agent server URL"
    ),
    authorization: Optional[str] = Header(None),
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
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        # Calculate offset from page number
        offset = (page - 1) * page_size

        # Convert status string to enum if provided
        status_enum = None
        if status:
            try:
                from fundamental_ocean.models import BenchmarkRunStatus

                status_enum = BenchmarkRunStatus(status)
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={"error": f"Invalid status value: {status}"},
                )

        with Ocean() as ocean:
            # Query benchmark runs using legacy queries for backward compatibility
            legacy_queries = LegacyBenchmarkRunQueries(ocean)
            runs = legacy_queries.list_with_legacy(
                status=status_enum,
                created_by=created_by,
                agent_server_url=agent_server_url,
                limit=page_size + 1,  # Get one extra to check has_more
                offset=offset,
            )

            # Check if there are more results
            has_more = len(runs) > page_size
            if has_more:
                runs = runs[:page_size]  # Remove the extra item

            # Hybrid approach: fetch fresh execution summaries for in-progress runs only
            # Terminal runs use cached data (it won't change), in-progress runs need real-time data
            in_progress_run_ids = [
                run.benchmark_run_id
                for run in runs
                if run.status not in TERMINAL_RUN_STATUSES
            ]

            # Batch fetch fresh execution summaries for in-progress runs (single query)
            fresh_summaries: Dict[str, Dict[str, int]] = {}
            if in_progress_run_ids:
                fresh_summaries = ocean.executions.get_batch_execution_summaries(
                    in_progress_run_ids
                )
                logger.debug(
                    f"Fetched fresh execution summaries for {len(in_progress_run_ids)} in-progress runs"
                )

            # Transform to response model
            run_items = []
            for run in runs:
                # Use fresh summary for in-progress runs, cached summary for terminal runs.
                # Note: fresh_summaries only contains runs that have executions with status set.
                # If an in-progress run has no executions (or all have NULL status), it won't
                # be in fresh_summaries, and we correctly fall back to cached data - which will
                # either be empty (accurate) or contain the last known state (best available).
                if run.benchmark_run_id in fresh_summaries:
                    execution_summary = fresh_summaries[run.benchmark_run_id]
                else:
                    execution_summary = dict(run.execution_summary or {})

                # Calculate not_started executions if applicable
                if run.total_executions and run.total_executions > 0:
                    # Sum up all accounted executions
                    accounted_count = sum(execution_summary.values())
                    missing_count = run.total_executions - accounted_count

                    if missing_count > 0:
                        # Use helper to determine status of missing executions
                        existing_cancelled = execution_summary.get("cancelled", 0)
                        _, missing_summary = compute_missing_execution_status(
                            run.status, missing_count, existing_cancelled
                        )
                        execution_summary.update(missing_summary)

                run_items.append(
                    BenchmarkRunBase(
                        benchmark_run_id=run.benchmark_run_id,
                        status=run.status.value if run.status else "unknown",
                        created_at=run.created_at,
                        updated_at=run.updated_at,
                        agent_commit_id=run.agent_commit_id,
                        description=run.description,
                        created_by=extract_created_by(run.metadata or {}),
                        total_executions=run.total_executions or 0,
                        execution_summary=execution_summary,
                        avg_programmatic_score=run.avg_programmatic_score,
                        score_stats_by_type=run.score_stats_by_type,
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
async def list_creators(
    authorization: Optional[str] = Header(None),
) -> CreatorsListResponse:
    """
    Get list of distinct creators who have created benchmark runs.

    Returns a list of unique usernames extracted from benchmark run metadata.
    Useful for populating filter dropdowns in the UI.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Collection endpoint for aggregated data
    - Returns 200 with list of creators
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        with Ocean() as ocean:
            # Use legacy queries to include old benchmark_runs table data
            legacy_queries = LegacyBenchmarkRunQueries(ocean)
            creators = legacy_queries.get_distinct_creators_with_legacy()
            return CreatorsListResponse(creators=creators)

    except Exception as e:
        logger.error(f"Error listing creators: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to list creators", "detail": str(e)},
        )


@router.get("/agent-server-urls", response_model=AgentServerUrlsListResponse)
async def list_agent_server_urls(
    authorization: Optional[str] = Header(None),
) -> AgentServerUrlsListResponse:
    """
    Get list of distinct agent server URLs from benchmark runs.

    Returns a list of unique agent server URLs from benchmark runs.
    Useful for populating filter dropdowns in the UI.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Collection endpoint for aggregated data
    - Returns 200 with list of agent server URLs
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        with Ocean() as ocean:
            # Use legacy queries to include old benchmark_runs table data
            legacy_queries = LegacyBenchmarkRunQueries(ocean)
            agent_server_urls = (
                legacy_queries.get_distinct_agent_server_urls_with_legacy()
            )
            return AgentServerUrlsListResponse(agent_server_urls=agent_server_urls)

    except Exception as e:
        logger.error(f"Error listing agent server URLs: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to list agent server URLs", "detail": str(e)},
        )
