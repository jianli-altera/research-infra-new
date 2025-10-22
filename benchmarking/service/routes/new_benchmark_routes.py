import uuid
from datetime import datetime, timezone
from typing import Optional, Union

from fastapi import Header
from fastapi.responses import JSONResponse
from fundamental_ocean import Ocean
from fundamental_ocean.models import TaskRun

from benchmarking.service.request_models import (
    StartBenchmarkRunByTagsRequest,
    StartBenchmarkRunByTaskIdsRequest,
)
from benchmarking.service.routes.benchmark_routes import benchmark_router
from benchmarking.service.routes.start_benchmark import execute_benchmark_run


@benchmark_router.post("/benchmark-runs")
async def start_benchmark_run(
    request: Union[StartBenchmarkRunByTagsRequest, StartBenchmarkRunByTaskIdsRequest],
    authorization: Optional[str] = Header(None),
):
    """Start a benchmark run with either explicit task runs or tag-based task discovery"""

    utc_now = datetime.now(timezone.utc)
    benchmark_run_id = f"benchmark_{utc_now.strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}"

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

    # Execute the benchmark run using shared logic
    return await execute_benchmark_run(
        benchmark_run_id, task_runs, request, authorization
    )
