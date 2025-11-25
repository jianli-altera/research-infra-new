"""Create endpoint for starting new benchmark runs."""

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional, Union

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse
from fundamental_ocean import Ocean
from fundamental_ocean.models import TaskRun

from benchmarking.service.request_models import (
    StartBenchmarkRunByTagsRequest,
    StartBenchmarkRunByTaskIdsRequest,
)
from benchmarking.service.routes.start_benchmark import execute_benchmark_run
from benchmarking.service.auth import require_auth, AuthenticationError

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/")
async def create_benchmark_run(
    request: Union[StartBenchmarkRunByTagsRequest, StartBenchmarkRunByTaskIdsRequest],
    authorization: Optional[str] = Header(None),
):
    """
    Start a new benchmark run with either explicit task runs or tag-based task discovery.

    This endpoint supports two request formats:
    1. **By Tags**: Provide tags to automatically discover and run tasks matching those tags
    2. **By Task IDs**: Provide explicit task_runs mapping with task IDs and configurations

    **REST API Conventions:**
    - POST method for creating a new resource
    - Plural noun for collection (/benchmark-runs)
    - Returns 201 Created on success with the created resource
    - Returns 404 if tasks not found (for tag-based discovery)
    - Returns 500 on server errors
    """
    # Require authentication first before any operations
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        utc_now = datetime.now(timezone.utc)
        benchmark_run_id = (
            f"benchmark_{utc_now.strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}"
        )

        task_runs = {}
        if isinstance(request, StartBenchmarkRunByTaskIdsRequest):
            # Direct task specification
            task_runs = request.task_runs
        else:
            # Tag-based task discovery
            with Ocean() as ocean:
                tasks = ocean.tasks.query_by_tags(
                    tags=request.tags, require_all=request.require_all_tags, limit=10000
                )
                if not tasks:
                    return JSONResponse(
                        status_code=404,
                        content={"error": f"Tasks not found with tags {request.tags}"},
                    )

            for task in tasks:
                task_runs[task.task_id] = TaskRun(
                    task_id=task.task_id,
                    task_repeat_count=request.task_repeat_count,
                    verifier_repeat_counts_per_task_repeat=request.verifier_repeat_counts_per_task_repeat,
                )

        # Execute the benchmark run using shared logic from start_benchmark.py
        response = await execute_benchmark_run(
            benchmark_run_id, task_runs, request, authorization
        )

        # If successful, return 201 Created instead of 200
        if isinstance(response, JSONResponse) and response.status_code == 200:
            response.status_code = 201
        elif not isinstance(response, JSONResponse):
            # Wrap non-JSONResponse in a 201 response
            return JSONResponse(
                status_code=201,
                content=response
                if isinstance(response, dict)
                else {"benchmark_run_id": benchmark_run_id},
            )

        return response

    except Exception as e:
        logger.error(f"Error creating benchmark run: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to create benchmark run: {str(e)}"},
        )
