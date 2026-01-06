"""Create endpoint for starting new benchmark runs."""

import asyncio
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Dict, Optional, Union
from urllib.parse import urlparse

import httpx
import modal
from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse
from fundamental_ocean import Ocean
from fundamental_ocean.models import BenchmarkRun, TaskRun

from benchmarking.service.auth import AuthenticationError, require_auth
from benchmarking.service.constants import get_shortcut_runner_app_name
from benchmarking.service.type.request_models import (
    StartBenchmarkRunByTagsRequest,
    StartBenchmarkRunByTaskIdsRequest,
)
from benchmarking.service.utils import extract_user_from_auth_header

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


async def execute_benchmark_run(
    benchmark_run_id: str,
    tasks_to_run: Dict[str, TaskRun],
    request: Union[StartBenchmarkRunByTagsRequest, StartBenchmarkRunByTaskIdsRequest],
    authorization: Optional[str] = None,
):
    """Shared logic for executing benchmark runs"""
    # Validate total runs to prevent excessive spawning
    total_runs = sum(task_run.task_repeat_count for task_run in tasks_to_run.values())
    max_runs = 10000 if request.bypass_rate_limit else 1000
    if total_runs > max_runs:
        return JSONResponse(
            status_code=400,
            content={
                "error": f"Too many total runs requested ({total_runs}). Maximum is {max_runs}."
            },
        )

    # Extract username from authorization header
    username = extract_user_from_auth_header(authorization)
    if username is None:
        return JSONResponse(
            status_code=401,
            content={
                "error": "Authentication required. Valid authorization header not provided."
            },
        )
    print(f"Extracted username: {username}")

    # Process each selected test with repeat count
    # Split Ocean operations to avoid holding connection during Modal spawns
    spawned = []
    failed = []
    spawned_functions = []
    tasks_cache = {}  # Cache fetched tasks

    # Phase 1: Fetch all tasks in a single Ocean context
    try:
        with Ocean() as ocean:
            for task_id, task_run in tasks_to_run.items():
                try:
                    task = ocean.tasks.get(task_id=task_id)
                    if not task:
                        logger.error(f"No task found in Ocean for task_id={task_id}")
                        failed.append(
                            {"task_id": task_id, "error": "Task not found in Ocean"}
                        )
                        continue
                    tasks_cache[task_id] = task
                except Exception as e:
                    logger.error(f"Failed to fetch task {task_id} from Ocean: {e}")
                    failed.append(
                        {"task_id": task_id, "error": f"Ocean query failed: {str(e)}"}
                    )
                    continue
    except Exception as e:
        logger.error(f"Ocean database error fetching tasks: {e}")
        return JSONResponse(
            status_code=500,
            content={
                "error": f"Database error fetching tasks: {str(e)}",
                "benchmark_run_id": benchmark_run_id,
                "spawned": spawned,
                "failed": failed,
            },
        )

    # Phase 2: Spawn Modal functions in parallel (no Ocean context held)
    # Prepare spawn tasks
    async def spawn_single_function(task_id, task, task_run, trial_number):
        """Helper to spawn a single Modal function and track result"""
        try:
            # Run Modal spawn in thread pool since it's blocking I/O
            loop = asyncio.get_event_loop()
            function_call = await loop.run_in_executor(
                None,
                lambda: modal.Function.from_name(
                    get_shortcut_runner_app_name(), "run_benchmark_task"
                ).spawn(
                    benchmark_run_id,
                    task,
                    task_run.verifier_repeat_counts_per_task_repeat,
                    request,
                    trial_number,
                ),
            )
            return {
                "status": "success",
                "task_id": task_id,
                "function_id": function_call.object_id,
            }
        except Exception as e:
            logger.error(
                f"Failed to spawn function for task {task_id}, trial {trial_number}: {e}"
            )
            return {"status": "failed", "task_id": task_id, "error": str(e)}

    # Collect all spawn tasks
    spawn_tasks = []
    for task_id, task_run in tasks_to_run.items():
        if task_id not in tasks_cache:
            continue  # Skip if task fetch failed

        task = tasks_cache[task_id]
        # Create spawn tasks for all trials of this task
        for trial_number in range(task_run.task_repeat_count):
            spawn_tasks.append(
                spawn_single_function(task_id, task, task_run, trial_number)
            )

    # Spawn all functions in parallel
    logger.info(f"Spawning {len(spawn_tasks)} Modal functions in parallel...")
    spawn_results = await asyncio.gather(*spawn_tasks)

    # Process results
    for result in spawn_results:
        if result["status"] == "success":
            spawned.append(result["task_id"])
            spawned_functions.append(
                {"task_id": result["task_id"], "function_id": result["function_id"]}
            )
        else:
            failed.append({"task_id": result["task_id"], "error": result["error"]})

    # Phase 3: Create benchmark run in a new Ocean context
    # Prepare metadata with username and spawned function IDs
    run_metadata = {"tasks": list(tasks_to_run.keys())}
    if username:
        run_metadata["username"] = username
    if spawned_functions:
        run_metadata["spawned_functions"] = spawned_functions
    # Add trigger_analysis flag to metadata so UI can show analysis dropdowns
    if request.trigger_analysis:
        run_metadata["trigger_analysis"] = True
    # Add max_concurrent_sessions to metadata for task execution
    if request.max_concurrent_sessions is not None:
        run_metadata["max_concurrent_sessions"] = request.max_concurrent_sessions

    # Fetch api_version from api_url/version
    if request.api_url:
        try:
            parsed_url = urlparse(request.api_url)
            base_url = f"{parsed_url.scheme}://{parsed_url.netloc}"
            headers = {}
            vercel_bypass = os.getenv("VERCEL_BYPASS_HEADER")
            if vercel_bypass:
                headers["x-vercel-protection-bypass"] = vercel_bypass
            version_response = httpx.get(
                f"{base_url}/version",
                timeout=5.0,
                headers=headers,
                follow_redirects=True,
            )
            if version_response.is_success:
                run_metadata["api_version"] = version_response.json()
        except Exception as e:
            logger.warning(
                f"Failed to fetch version from {request.api_url}/version: {e}"
            )

    try:
        # Normalize URLs by removing trailing slashes for consistent storage/filtering
        agent_server_url = request.agent_server_url.rstrip("/")
        api_url = request.api_url.rstrip("/")

        with Ocean() as ocean:
            benchmark_run = BenchmarkRun(
                benchmark_run_id=benchmark_run_id,
                task_runs=tasks_to_run,
                agent_server_url=agent_server_url,
                api_url=api_url,
                description=request.description,
                status_by_execution_id={},
                metadata=run_metadata,
            )
            created_benchmark_run = ocean.benchmark_runs.create(benchmark_run)
            if not created_benchmark_run:
                logger.error(f"Failed to create benchmark run: {benchmark_run}")
                return JSONResponse(
                    status_code=500,
                    content={
                        "error": "Failed to create benchmark run in database",
                        "benchmark_run_id": benchmark_run_id,
                        "spawned": spawned,
                        "failed": failed,
                    },
                )
    except Exception as e:
        logger.error(f"Ocean database error creating benchmark run: {e}")
        return JSONResponse(
            status_code=500,
            content={
                "error": f"Database error creating benchmark run: {str(e)}",
                "benchmark_run_id": benchmark_run_id,
                "spawned": spawned,
                "failed": failed,
            },
        )

    return JSONResponse(
        content={
            "benchmark_run_id": created_benchmark_run.benchmark_run_id,
            "spawned": spawned,
            "failed": failed,
            "total_runs": sum(
                task_run.task_repeat_count for task_run in tasks_to_run.values()
            ),
            "matched_tasks": list(tasks_to_run.keys()),
            "existing_run_id": getattr(request, "existing_run_id", None),
        }
    )
