import logging
import os
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Union

import modal
from fundamental_ocean import Ocean
from fundamental_ocean.models import (
    AgentTrace,
    BenchmarkExecution,
    Task,
    VerificationType,
)

from benchmarking.runners.playwright_runner import ShortcutRunner
from benchmarking.service.constants import SHORTCUT_RUNNER_APP_NAME
from benchmarking.service.main import get_cookie, get_modal_url, renew_cookie_impl
from benchmarking.service.request_models import (
    StartBenchmarkRunByTagsRequest,
    StartBenchmarkRunByTaskIdsRequest,
)
from benchmarking.service.utils import resolve_path

COOKIE_FILE = "/data/metadata/cookie/cookie.json"


def save_execution_to_ocean(
    benchmark_run_id: str,
    task: Task,
    result,
    execution_start_time: datetime,
    execution_end_time: datetime,
    request: Union[StartBenchmarkRunByTagsRequest, StartBenchmarkRunByTaskIdsRequest],
    trial_number: int,
    url: str,
) -> str | None:
    """
    Save benchmark execution to Ocean database.

    Args:
        benchmark_run_id: ID of the benchmark run
        task: Task being executed
        result: Execution result from ShortcutRunner
        execution_start_time: When execution started
        execution_end_time: When execution ended
        request: Request containing configuration
        trial_number: Trial number for this execution
        url: URL where execution was run

    Returns:
        Ocean execution ID if successful, None otherwise
    """
    print("🔵 Writing execution and verifications to Ocean...")

    # Build execution metadata
    execution_metadata = {
        "modal_url": get_modal_url(),
        "task_description": task.description,
        "trial_number": trial_number,
    }
    if hasattr(result, "share_link") and result.share_link:
        execution_metadata["share_link"] = result.share_link

    # Build execution context (should always be defined, not conditional)
    execution_context = {
        "url": url,
        "tags": task.tags if task.tags else [],
        "agent_commit_id": request.agent_commit_id if request.agent_commit_id else None,
    }

    ocean_execution_id = None
    try:
        with Ocean() as ocean:
            # Add agent trace and model to execution metadata
            agent_trace = AgentTrace(
                agent_name="shortcut",
                model=request.model,
                message_history=result.conversation_parts,
            )

            # Create BenchmarkExecution model for the ocean write
            # Calculate duration in milliseconds
            duration_ms = (
                execution_end_time - execution_start_time
            ).total_seconds() * 1000

            execution = BenchmarkExecution(
                agent_trace=agent_trace,
                benchmark_run_id=benchmark_run_id,
                task_id=task.task_id,
                output_files=[result.output_file],
                code_execution_environment="spreadjs",
                started_at=execution_start_time,
                ended_at=execution_end_time,
                duration_ms=duration_ms,
                metadata=execution_metadata,
                execution_context=execution_context,
            )

            # Write to Ocean
            created = ocean.executions.create(execution)
            ocean_execution_id = created.id
            print(
                f"🔵 Successfully wrote to Ocean: execution ID {ocean_execution_id}, no verifications yet"
            )

    except Exception as e:
        print(f"⚠️ Failed to write to Ocean: {e}")
        # Don't fail the entire run if Ocean write fails
        logging.error(f"Ocean write failed: {traceback.format_exc()}", exc_info=True)

    return ocean_execution_id


async def run_benchmark_task_impl(
    benchmark_run_id: str,
    task: Task,
    verifier_frequencies: Dict[VerificationType, int],
    request: Union[StartBenchmarkRunByTaskIdsRequest, StartBenchmarkRunByTagsRequest],
    trial_number: int,
):
    url = request.api_url.rstrip("/")
    if request.agent_server_url:
        url += f"/?experimentalAgent=true&apiUrl={request.agent_server_url}"

    print(f"🔵 RUNNING SHORTCUT..., {url}")

    cookie = get_cookie(COOKIE_FILE, url)
    if not cookie:
        cookie = await renew_cookie_impl(url)

    # Run the shortcut.
    DEFAULT_INPUT_FILE = Path(__file__).parent / "empty_file.xlsx"
    supplementary_file_paths = task.reference_data_files or []

    input_file = task.initial_files or DEFAULT_INPUT_FILE
    print(f"🔵 SUPPLEMENTARY FILES..., {supplementary_file_paths}")
    print(f"🔵 RUNNING SHORTCUT..., {task}")
    # Construct the Modal URL
    execution_start_time = datetime.now(timezone.utc)

    # Normal execution path
    # Initialize runner with existing session
    runner = ShortcutRunner(
        test_url=url,
        session_cookie=cookie,
        vercel_bypass_header=os.getenv("VERCEL_BYPASS_HEADER"),
        video_dir=f"/data/task/{benchmark_run_id}/video",
        record_video=True,
        capture_network=True,
        downloads_path="downloads",
        query_params={
            "model": request.model,
        },
    )

    # Run the query and track execution timing
    result = await runner.run(
        user_query=task.description,
        input_file=resolve_path(input_file),
        supplementary_file_paths=resolve_path(supplementary_file_paths),
        output_dir=f"/data/task/{benchmark_run_id}/outputs",
        task_name="simple_run",
        timeout_ms=2700000,  # 45 minutes
    )
    execution_end_time = datetime.now(timezone.utc)

    # Create BenchmarkExecution model
    # Collect all output files created during execution
    if not result.output_file:
        raise ValueError(f"🔵 No agent output file found for task {task.task_id}")
    print(f"🔵 Agent output file: {result.output_file}")

    # Save execution to Ocean
    ocean_execution_id = save_execution_to_ocean(
        benchmark_run_id=benchmark_run_id,
        task=task,
        result=result,
        execution_start_time=execution_start_time,
        execution_end_time=execution_end_time,
        request=request,
        trial_number=trial_number,
        url=url,
    )

    # Stage 2: Check if we need to run validation
    if not task.golden_files:
        return {"status": "success", "output_file": result.output_file}

    golden_handles = []
    print(
        f"🔵 RUNNING VALIDATION ({sum(verifier_frequencies.values())} runs in parallel)..."
    )

    # Create tasks for parallel execution using Modal's spawn
    for verifier_type, frequency in verifier_frequencies.items():
        for trial_number in range(frequency):
            print(
                f"🔵 Spawning verification {verifier_type.value} {trial_number + 1}/{frequency}..."
            )
            # Use spawn for non-blocking parallel execution
            handle = modal.Function.from_name(
                SHORTCUT_RUNNER_APP_NAME, "run_verification"
            ).spawn(
                task=task,
                verification_type=verifier_type,
                agent_output_files=[result.output_file],
                execution_id=ocean_execution_id,
            )
            golden_handles.append(handle)

    return {"status": "success", "output_file": result.output_file}
