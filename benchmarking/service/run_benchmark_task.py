import logging
import os
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Union
from urllib.parse import parse_qs, urlparse

import httpx
import modal
from fundamental_ocean import Ocean
from fundamental_ocean.models import (
    BenchmarkExecution,
    BenchmarkRunStatus,
    ExecutionStatus,
    Task,
    VerificationType,
)

from benchmarking.runners.sdk_runner import SdkRunner
from benchmarking.service.concurrency_control import BenchmarkRunSemaphore
from benchmarking.service.constants import get_shortcut_runner_app_name
from benchmarking.service.main import get_api_url, get_modal_url
from benchmarking.service.type.request_models import (
    StartBenchmarkRunByTagsRequest,
    StartBenchmarkRunByTaskIdsRequest,
)
from benchmarking.service.utils import (
    construct_client_id,
    link_langsmith_trace_to_benchmark_execution,
    resolve_path,
    update_benchmark_status,
)
from fundamental_ocean.utils.execution_utils import is_execution_incomplete


def create_execution_in_ocean(
    benchmark_run_id: str,
    task: Task,
    execution_start_time: datetime,
    request: Union[StartBenchmarkRunByTaskIdsRequest, StartBenchmarkRunByTagsRequest],
    trial_number: int,
    url: str,
) -> str | None:
    """
    Create initial benchmark execution entry in Ocean database before agent starts.

    Args:
        benchmark_run_id: ID of the benchmark run
        task: Task being executed
        execution_start_time: When execution started
        request: Request containing configuration
        trial_number: Trial number for this execution
        url: URL where execution was run

    Returns:
        Ocean execution ID if successful, None otherwise
    """
    print("🔵 Creating execution entry in Ocean...")

    # Build execution metadata
    execution_metadata = {
        "modal_url": get_modal_url(),
        "task_description": task.description,
        "trial_number": trial_number,
    }

    # Build execution context
    execution_context = {
        "url": url,
        "tags": task.tags if task.tags else [],
        "agent_commit_id": request.agent_commit_id if request.agent_commit_id else None,
        "api_version": None,
    }

    # Fetch version info from api_url/version
    try:
        parsed_url = urlparse(url)
        base_url = f"{parsed_url.scheme}://{parsed_url.netloc}"
        headers = {}
        vercel_bypass = os.getenv("VERCEL_BYPASS_HEADER")
        if vercel_bypass:
            headers["x-vercel-protection-bypass"] = vercel_bypass
        version_response = httpx.get(
            f"{base_url}/version", timeout=5.0, headers=headers, follow_redirects=True
        )
        if version_response.is_success:
            execution_context["api_version"] = version_response.json()
    except Exception as e:
        logging.warning(f"Failed to fetch version from {url}/version: {e}")

    ocean_execution_id = None
    try:
        with Ocean() as ocean:
            # Create BenchmarkExecution with initial data
            execution = BenchmarkExecution(
                benchmark_run_id=benchmark_run_id,
                task_id=task.task_id,
                code_execution_environment=request.environment_type,
                started_at=execution_start_time,
                metadata=execution_metadata,
                execution_context=execution_context,
                status=ExecutionStatus.NOT_STARTED,
            )

            # Write to Ocean
            created = ocean.executions.create(execution)
            ocean_execution_id = created.id
            print(f"🔵 Created execution entry in Ocean: {ocean_execution_id}")

    except Exception as e:
        print(f"⚠️ Failed to create execution in Ocean: {e}")
        logging.error(f"Ocean create failed: {traceback.format_exc()}", exc_info=True)

    return ocean_execution_id


def update_execution_in_ocean(
    ocean_execution_id: str,
    benchmark_run_id: str,
    task_id: str,
    result,
    execution_end_time: datetime,
    api_url: str,
) -> None:
    """
    Update benchmark execution in Ocean database after agent completes.

    Args:
        ocean_execution_id: Ocean execution ID to update
        benchmark_run_id: ID of the benchmark run
        task_id: Task ID
        result: Execution result from ShortcutRunner
        execution_end_time: When execution ended
        api_url: API URL for the benchmark run
    """
    print(f"🔵 Updating execution {ocean_execution_id} in Ocean with results...")

    try:
        with Ocean() as ocean:
            # Get existing execution to merge metadata
            existing_execution = ocean.executions.get(execution_id=ocean_execution_id)
            updated_metadata = existing_execution.metadata or {}
            if hasattr(result, "share_link") and result.share_link:
                updated_metadata["share_link"] = result.share_link
            if hasattr(result, "modal_volume_url") and result.modal_volume_url:
                updated_metadata["modal_volume_url"] = result.modal_volume_url
            if hasattr(result, "conversation_parts") and result.conversation_parts:
                updated_metadata["conversation_parts"] = result.conversation_parts
            if hasattr(result, "session_id") and result.session_id:
                updated_metadata["session_id"] = result.session_id

            # Update execution with results using proper API FIRST
            # This ensures the execution is updated even if trace linking fails or hangs
            # Note: Status is managed by the caller (will be set to COMPLETED or VERIFYING)
            ocean.executions.update(
                execution_id=ocean_execution_id,
                output_files=[result.output_file],
                ended_at=execution_end_time,
                metadata=updated_metadata,
            )

            # Extract run_id from share_link for longcut benchmarks
            run_id = None
            if (
                "longcut" in benchmark_run_id
                and hasattr(result, "share_link")
                and result.share_link
            ):
                # Parse run_id from share_link query parameter
                parsed_url = urlparse(result.share_link)
                query_params = parse_qs(parsed_url.query)
                run_id = query_params.get("run_id", [None])[0]

            # Construct client_id for trace linking
            client_id = construct_client_id(
                benchmark_run_id=benchmark_run_id,
                task_id=task_id,
                trial_number=updated_metadata.get("trial_number", 0),
                run_id=run_id,
            )

            # Link langsmith trace AFTER updating execution (non-blocking, with error handling)
            # This operation can be slow and shouldn't block the execution update
            try:
                raise Exception("Langsmith trace linking is disabled")
                link_langsmith_trace_to_benchmark_execution(
                    benchmark_run_id=benchmark_run_id,
                    ocean_execution_id=ocean_execution_id,
                    client_id=client_id,
                    api_url=api_url,
                )
            except Exception as trace_error:
                # Log the error but don't fail the execution update
                print(
                    f"⚠️ Failed to link langsmith trace for {ocean_execution_id}: {trace_error}"
                )
                logging.warning(f"Langsmith trace linking failed: {trace_error}")
            print(f"🔵 Successfully updated execution {ocean_execution_id} in Ocean")

    except Exception as e:
        print(f"⚠️ Failed to update execution in Ocean: {e}")
        logging.error(f"Ocean update failed: {traceback.format_exc()}", exc_info=True)


def is_benchmark_run_cancelled(benchmark_run_id: str) -> bool:
    """
    Check if the benchmark run has been cancelled.

    This is called before starting a task to allow early exit if the run
    was cancelled while tasks were queued waiting for execution slots.
    """
    try:
        with Ocean() as ocean:
            benchmark_run = ocean.benchmark_runs.get_by_id(benchmark_run_id)
            if benchmark_run and benchmark_run.status == BenchmarkRunStatus.CANCELLED:
                return True
    except Exception as e:
        logging.warning(f"Failed to check benchmark run cancellation status: {e}")
    return False


async def run_benchmark_task_impl(
    benchmark_run_id: str,
    task: Task,
    verifier_frequencies: Dict[VerificationType, int],
    request: Union[StartBenchmarkRunByTaskIdsRequest, StartBenchmarkRunByTagsRequest],
    trial_number: int,
):
    environment_url = request.api_url.rstrip("/")

    print(f"🔵 Starting benchmark task for {task.task_id}, trial {trial_number}")
    print(f"🔵 Environment URL: {environment_url}")

    # Check if benchmark run was cancelled BEFORE doing any work
    # This catches tasks that were queued and waiting for an execution slot
    if is_benchmark_run_cancelled(benchmark_run_id):
        print(
            f"⚠️ Benchmark run {benchmark_run_id} has been cancelled, "
            f"skipping task {task.task_id} trial {trial_number}"
        )
        return {"status": "cancelled", "message": "Benchmark run was cancelled"}

    # Step 1: Create execution entry in Ocean BEFORE running agent
    execution_start_time = datetime.now(timezone.utc)
    ocean_execution_id = create_execution_in_ocean(
        benchmark_run_id=benchmark_run_id,
        task=task,
        execution_start_time=execution_start_time,
        request=request,
        trial_number=trial_number,
        url=environment_url,
    )

    if not ocean_execution_id:
        error_msg = "Failed to create execution entry in Ocean"
        update_benchmark_status(
            benchmark_run_id=benchmark_run_id,
            execution_id=ocean_execution_id,
            status=ExecutionStatus.AGENT_FAILED,
            error_message=error_msg,
        )
        raise ValueError(error_msg)

    # Step 2: Acquire concurrency control semaphore
    print(f"🔵 Checking concurrency control for benchmark run {benchmark_run_id}")
    semaphore = BenchmarkRunSemaphore.from_benchmark_run_id(benchmark_run_id)

    try:
        async with semaphore:
            print("🔵 Acquired execution slot, starting agent...")

            # Check again after acquiring semaphore - cancellation may have occurred while waiting
            if is_benchmark_run_cancelled(benchmark_run_id):
                print(
                    f"⚠️ Benchmark run {benchmark_run_id} was cancelled while waiting for slot, "
                    f"skipping task {task.task_id} trial {trial_number}"
                )
                # Mark the execution as cancelled since we already created it
                update_benchmark_status(
                    benchmark_run_id=benchmark_run_id,
                    execution_id=ocean_execution_id,
                    status=ExecutionStatus.CANCELLED,
                )
                return {"status": "cancelled", "message": "Benchmark run was cancelled"}

            # Step 3: Update status to AGENT_RUNNING
            update_benchmark_status(
                benchmark_run_id=benchmark_run_id,
                execution_id=ocean_execution_id,
                status=ExecutionStatus.AGENT_RUNNING,
            )

            # Step 4: Run the agent
            await _run_agent_and_verify(
                benchmark_run_id=benchmark_run_id,
                task=task,
                verifier_frequencies=verifier_frequencies,
                request=request,
                trial_number=trial_number,
                ocean_execution_id=ocean_execution_id,
                environment_url=environment_url,
            )
    except TimeoutError:
        error_msg = (
            f"Timeout waiting for concurrency slot in benchmark run {benchmark_run_id}"
        )
        print(f"✗ {error_msg}")
        update_benchmark_status(
            benchmark_run_id=benchmark_run_id,
            execution_id=ocean_execution_id,
            status=ExecutionStatus.AGENT_FAILED,
            error_message=error_msg,
        )
        raise


async def _run_agent_and_verify(
    benchmark_run_id: str,
    task: Task,
    verifier_frequencies: Dict[VerificationType, int],
    request: Union[StartBenchmarkRunByTaskIdsRequest, StartBenchmarkRunByTagsRequest],
    trial_number: int,
    ocean_execution_id: str,
    environment_url: str,
):
    """Execute the agent and verification process."""
    # Step 1: Run the agent
    DEFAULT_INPUT_FILE = Path(__file__).parent / "empty_file.xlsx"
    supplementary_file_paths = task.supplementary_files or []
    input_file = task.initial_files or DEFAULT_INPUT_FILE

    print(f"🔵 SUPPLEMENTARY FILES..., {supplementary_file_paths}")
    print(f"🔵 RUNNING SHORTCUT..., {task}")

    supplementary_file_urls = []
    if supplementary_file_paths:
        modal_url = get_api_url()
        for file_path in supplementary_file_paths:
            str_path = str(file_path)
            if not str_path.startswith("/benchmarks"):
                if not str_path.startswith("/"):
                    str_path = "/" + str_path
                str_path = "/benchmarks" + str_path
            str_path = str_path.replace("//", "/")
            file_url = f"{modal_url}/files{str_path}"
            supplementary_file_urls.append(file_url)
            print(f"🔵 Supplementary file URL: {file_url}")

    print(f"🔵 SUPPLEMENTARY FILE URLS: {supplementary_file_urls}")

    # Get executor URL - check multiple sources in priority order:
    # 1. SESSION_API_URL (computed at deployment time, default)
    # 2. SPREADJS_EXECUTOR_ENDPOINT (from executor-secret, for overrides like ngrok)
    executor_url = os.getenv("SESSION_API_URL")

    if executor_url:
        print(f"🔵 Using computed session API URL: {executor_url}")
    else:
        # Fallback to secret if SESSION_API_URL not set
        executor_url = os.getenv("SPREADJS_EXECUTOR_ENDPOINT")
        if not executor_url:
            raise ValueError(
                "No executor URL configured. Either SESSION_API_URL must be set at deployment time "
                "or SPREADJS_EXECUTOR_ENDPOINT must be set in executor-secret."
            )
        print(f"🔵 Using executor URL from secret: {executor_url}")

    # Initialize SDK runner
    timeout_seconds = request.timeout_minutes * 60
    agent_server_url = request.agent_server_url.rstrip("/")
    runner = SdkRunner(
        executor_url=executor_url,
        environment_url=environment_url,
        agent_url=agent_server_url,
        timeout_seconds=timeout_seconds,
        environment_type=request.environment_type,
    )

    # Construct client_id for this run (format: benchmark_run_id:task_id:session_id)
    # The session_id will be appended by the SDK when the session is created
    # For now, we construct the base client_id without session_id
    base_client_id = f"{benchmark_run_id}:{task.task_id}_run_{trial_number}"

    # Run the query and track execution timing
    # Use task-specific output directory to avoid conflicts between tasks/trials
    task_output_dir = (
        f"/data/task/{benchmark_run_id}/task_{task.task_id}_run_{trial_number}/outputs"
    )
    result = await runner.run(
        user_query=task.description,
        input_file=resolve_path(input_file),
        supplementary_file_urls=supplementary_file_urls,
        output_dir=task_output_dir,
        task_name="simple_run",
        client_id=base_client_id,
    )
    execution_end_time = datetime.now(timezone.utc)

    # Validate output file - use actual error from SDK if available
    if not result.output_file:
        if result.error:
            error_msg = result.error
        else:
            error_msg = f"No agent output file found for task {task.task_id}"
        update_benchmark_status(
            benchmark_run_id=benchmark_run_id,
            execution_id=ocean_execution_id,
            status=ExecutionStatus.AGENT_FAILED,
            error_message=error_msg,
        )
        raise ValueError(error_msg)
    print(f"🔵 Agent output file: {result.output_file}")

    # Step 4: Update execution in Ocean with results
    update_execution_in_ocean(
        ocean_execution_id=ocean_execution_id,
        benchmark_run_id=benchmark_run_id,
        task_id=task.task_id,
        result=result,
        execution_end_time=execution_end_time,
        api_url=request.api_url,
    )

    # Step 5: Check if execution was interrupted (agent didn't finish responding)
    # Interrupted executions still get verified/scored, but with INTERRUPTED final status
    execution_was_interrupted = hasattr(
        result, "conversation_parts"
    ) and is_execution_incomplete(result.conversation_parts, "completed")

    if execution_was_interrupted:
        print(
            "🔵 Execution was interrupted (agent didn't finish responding), "
            "will still run verification but mark as INTERRUPTED"
        )

    # Step 6: Check if we need to run validation
    if (
        not task.golden_files and not task.reference_data_files
    ) or not verifier_frequencies:
        # No verification needed - use appropriate final status
        final_status = (
            ExecutionStatus.INTERRUPTED
            if execution_was_interrupted
            else ExecutionStatus.COMPLETED
        )
        print(
            f"🔵 No golden files or reference data files found, skipping verification and marking as {final_status.value.upper()}"
        )
        update_benchmark_status(
            benchmark_run_id=benchmark_run_id,
            execution_id=ocean_execution_id,
            status=final_status,
        )
        status_result = "interrupted" if execution_was_interrupted else "success"
        return {"status": status_result, "output_file": result.output_file}

    # Update status to VERIFYING before spawning verifications
    update_benchmark_status(
        benchmark_run_id=benchmark_run_id,
        execution_id=ocean_execution_id,
        status=ExecutionStatus.VERIFYING,
    )

    # Spawn verification tasks
    golden_handles = []
    print(
        f"🔵 RUNNING VALIDATION ({sum(verifier_frequencies.values())} runs in parallel)..."
    )

    # Determine final status for verification completion
    verification_final_status = (
        ExecutionStatus.INTERRUPTED.value if execution_was_interrupted else None
    )

    for verifier_type, frequency in verifier_frequencies.items():
        for trial_number in range(frequency):
            print(
                f"🔵 Spawning verification {verifier_type.value} {trial_number + 1}/{frequency}..."
            )
            # Use spawn for non-blocking parallel execution
            handle = modal.Function.from_name(
                get_shortcut_runner_app_name(), "run_verification"
            ).spawn(
                task_definition=task,
                verification_type=verifier_type,
                agent_output_files=[result.output_file],
                execution_id=ocean_execution_id,
                trigger_analysis=request.trigger_analysis,
                final_status=verification_final_status,
            )
            golden_handles.append(handle)

    status_result = "interrupted" if execution_was_interrupted else "success"
    return {"status": status_result, "output_file": result.output_file}
