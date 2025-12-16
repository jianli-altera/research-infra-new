import logging
import os
import shutil
from datetime import datetime, timezone
from typing import Optional

import httpx
import modal
from fundamental_ocean import Ocean
from fundamental_ocean.models import ExecutionStatus, Task, VerificationType

from benchmarking.deployment.modal_constants import BENCHMARK_SERVICE
from benchmarking.deployment.modal_utils import get_modal_url
from benchmarking.service.constants import get_shortcut_runner_app_name
from benchmarking.service.db.database import BenchmarkDatabase
from benchmarking.service.type.verification_models import (
    VERIFICATION_TYPE_TO_VERIFIER,
    VerificationResponse,
    add_ai_summary_to_result,
    determine_verification_type,
)
from benchmarking.service.utils import (
    save_programmatic_verification,
    update_benchmark_status,
)

logger = logging.getLogger(__name__)


async def run_verification_impl(
    agent_output_files: list[str],
    task_definition: Task | None = None,
    verification_type: VerificationType | str | None = None,
    summarize: bool = False,
    execution_id: Optional[str] = None,
    trigger_analysis: bool = False,
    fetch_trace: bool = False,
    final_status: Optional[str] = None,
) -> VerificationResponse:
    print(f"Task definition: {task_definition}")
    print(f"Agent output files: {agent_output_files}")
    if (agent_output_files and not agent_output_files[0]) or not agent_output_files:
        raise ValueError("Agent output files are required for verification")

    # Convert string to enum if needed
    if verification_type is not None and not isinstance(
        verification_type, VerificationType
    ):
        try:
            verification_type = VerificationType(verification_type)
        except (ValueError, KeyError) as e:
            raise ValueError(
                f"Invalid verification_type '{verification_type}'. "
                f"Must be one of: {[v.value for v in VerificationType]}"
            ) from e

    # Fall back to inferring from tags if not provided
    if verification_type is None:
        if not task_definition or not task_definition.tags:
            raise ValueError(
                "verification_type must be provided or task must have tags to infer verification type"
            )
        verification_type = determine_verification_type(task_definition.tags)

    # Fetch execution data once if execution_id is provided, before verification
    # This avoids multiple Ocean connections to fetch the same data
    benchmark_run_id = None
    if execution_id:
        with Ocean() as ocean:
            execution = ocean.executions.get(execution_id=execution_id)
            if not execution:
                raise ValueError(
                    f"Execution not found for execution_id: {execution_id}"
                )
            benchmark_run_id = execution.benchmark_run_id
            if not benchmark_run_id:
                error_message = (
                    f"Benchmark run not found for execution_id: {execution_id}"
                )
                # Record VERIFICATION_FAILED in execution metadata since we can't update benchmark run status
                try:
                    updated_metadata = execution.metadata or {}
                    updated_metadata["error"] = error_message
                    updated_metadata["status"] = ExecutionStatus.VERIFICATION_FAILED
                    updated_metadata["error_timestamp"] = datetime.now(
                        timezone.utc
                    ).isoformat()
                    ocean.executions.update(
                        execution_id=execution_id,
                        metadata=updated_metadata,
                    )
                    logger.info(
                        f"Stored VERIFICATION_FAILED in execution metadata for {execution_id}"
                    )
                except Exception as e:
                    logger.warning(f"Failed to update execution metadata: {e}")
                raise ValueError(error_message)

    result = await programmatic_verification(
        execution_id=execution_id,
        agent_output_files=agent_output_files,
        task_definition=task_definition,
        verification_type=verification_type,
        benchmark_run_id=benchmark_run_id,  # Pass pre-fetched value
    )

    # Save to database if execution_id is provided
    if execution_id:
        print(f"🔵 Saving to database for execution ID: {execution_id}")
        await save_programmatic_verification(
            result, task_definition, execution_id, fetch_trace
        )

        # Track benchmark completion - returns True if benchmark is newly complete
        # Use try-catch to prevent verification failure if database tracking fails
        db = BenchmarkDatabase()
        benchmark_newly_complete = False
        try:
            benchmark_newly_complete = await db.increment_programmatic_complete(
                benchmark_run_id
            )
        except Exception as e:
            # Log warning but don't crash verification if tracking fails
            logging.warning(
                f"Failed to track programmatic completion for {benchmark_run_id}: {e}"
            )

        # Trigger Kraken analysis ONCE when the last verification completes
        # This is safe because increment_programmatic_complete is atomic and
        # only returns True for the FIRST verification that completes the benchmark
        if benchmark_newly_complete and trigger_analysis:
            print(
                f"🔵 Benchmark {benchmark_run_id} is now complete. Triggering Kraken analysis..."
            )
            try:
                # Construct the benchmark API URL dynamically
                benchmark_api_url = get_modal_url(BENCHMARK_SERVICE, "benchmark-api")
                analyze_endpoint = (
                    f"{benchmark_api_url}/analyze_benchmark/{benchmark_run_id}"
                )

                # Call the analyze_benchmark endpoint asynchronously
                # The endpoint will handle status updates and analysis execution
                async with httpx.AsyncClient(timeout=30.0) as client:
                    response = await client.post(analyze_endpoint)
                    response.raise_for_status()
                    response.json()

            except Exception as e:
                logger.error(
                    f"Failed to trigger Kraken analysis for {benchmark_run_id}: {e}"
                )
                # Analysis can still be triggered manually later via the endpoint

        # Mark verification as completed (analysis runs independently)
        # Use final_status if provided (e.g., INTERRUPTED for interrupted executions)
        completion_status = ExecutionStatus.COMPLETED
        if final_status:
            try:
                completion_status = ExecutionStatus(final_status)
            except (ValueError, KeyError):
                logger.warning(
                    f"Invalid final_status '{final_status}', using COMPLETED"
                )
        update_benchmark_status(
            benchmark_run_id=benchmark_run_id,
            execution_id=execution_id,
            status=completion_status,
        )

    # Generate AI summary if annotated output exists
    if (
        summarize
        and result.annotated_output_path
        and os.path.exists(result.annotated_output_path)
    ):
        try:
            result = await add_summary(result, task_definition)
        except Exception as e:
            logging.error(f"Failed to generate AI summary: {e}")

        # Update execution metadata with details and share link
        # Consolidate with earlier Ocean context by moving metadata update logic
        with Ocean() as ocean:
            execution = ocean.executions.get(execution_id=execution_id)
            if not execution:
                update_benchmark_status(
                    benchmark_run_id=benchmark_run_id,
                    execution_id=execution_id,
                    status=ExecutionStatus.VERIFICATION_FAILED,
                )
                raise ValueError(
                    f"Execution not found for execution_id: {execution_id}"
                )
            metadata = execution.metadata or {}
            if result.details:
                metadata["programmatic_details"] = result.details
            if result.details_share_link:
                metadata["details_share_link"] = result.details_share_link
            ocean.executions.update(execution_id, metadata=metadata)

    return result


async def programmatic_verification(
    execution_id: str,
    agent_output_files: list[str],
    task_definition: Task,
    verification_type: VerificationType,
    benchmark_run_id: Optional[
        str
    ] = None,  # Required when execution_id is provided (validated by caller)
) -> VerificationResponse:
    if not task_definition.reference_data_files or not agent_output_files:
        error_message = (
            "Golden file and output file are required for programmatic verification"
        )
        if execution_id:
            update_benchmark_status(
                benchmark_run_id=benchmark_run_id,
                execution_id=execution_id,
                status=ExecutionStatus.VERIFICATION_FAILED,
                error_message=error_message,
            )
        raise ValueError(error_message)

    # Helper function to ensure paths are prefixed with /data/benchmark
    def ensure_benchmark_prefix(
        paths: list[str], prefixes: list[str] = ["/data/benchmarks"]
    ) -> list[str]:
        result = []
        for path in paths:
            if not any(path.startswith(prefix) for prefix in prefixes):
                for prefix in prefixes:
                    if os.path.exists(f"{prefix}/{path.lstrip('/')}"):
                        path = f"{prefix}/{path.lstrip('/')}"
                        break
            result.append(path)
        return result

    # Ensure all file paths are prefixed with /data/benchmarks
    agent_output_files = ensure_benchmark_prefix(
        agent_output_files, ["/data/task", "/data/benchmark_runs"]
    )
    reference_data_files = ensure_benchmark_prefix(
        [task_definition.reference_data_files]
    )[0]
    initial_data_files = ensure_benchmark_prefix([task_definition.initial_files])[0]

    # Create work directory for verification
    work_dir = os.path.dirname(agent_output_files[0])
    os.makedirs(work_dir, exist_ok=True)
    verifier_fn = VERIFICATION_TYPE_TO_VERIFIER[verification_type]
    print(
        f"Running verification type: {verification_type} on task {task_definition.task_id}"
    )

    try:
        # Copy agent output to work directory so verifier can create colored version
        work_agent_path = os.path.join(work_dir, "output.xlsx")

        # Only copy if source and destination are different files
        if not os.path.exists(work_agent_path) or not os.path.samefile(
            agent_output_files[0], work_agent_path
        ):
            shutil.copyfile(agent_output_files[0], work_agent_path)

        # Run the appropriate verifier
        score: float | None = verifier_fn(
            input_path=initial_data_files,
            golden_path=reference_data_files,
            agent_path=work_agent_path,
            task_metadata=task_definition.metadata,
            color_output=True,
        )
        # Handle None score (task cannot be verified)
        if score is None:
            logger.warning(
                f"Verifier returned None for task {task_definition.task_id} when the agent output file is identical to the initial file"
            )
            error_message = "Task cannot be verified when the agent output file is identical to the initial file"
            programmatic_verification_result = VerificationResponse(
                score=-1.0,
                verification_type=verification_type,
                success=False,
                error=error_message,
            )
            if execution_id:
                update_benchmark_status(
                    benchmark_run_id=benchmark_run_id,
                    execution_id=execution_id,
                    status=ExecutionStatus.VERIFICATION_FAILED,
                    error_message=error_message,
                )
            return programmatic_verification_result

        # Convert score to 0-10 scale (verifiers return 0-1)
        scaled_score = score * 10.0

        # Find the annotated output file
        annotated_output_path = None

        colored_filename = "output_colored_accuracy.xlsx"
        if verification_type == VerificationType.SPREADSHEET_BENCHMARK:
            colored_filename = "output_colored_spreadsheetbench.xlsx"

        annotated_output_path = os.path.join(work_dir, colored_filename)
        if not os.path.exists(annotated_output_path):
            logger.warning(
                f"Expected annotated output at {annotated_output_path} but not found"
            )
            annotated_output_path = None

        logger.info(
            f"Verification complete: score={scaled_score:.2f}, type={verification_type}"
        )

        programmatic_verification_result = VerificationResponse(
            score=scaled_score,
            verification_type=verification_type,
            annotated_output_path=annotated_output_path,
            success=True,
        )
        return programmatic_verification_result

    except Exception as e:
        logger.error(f"Verification failed: {e}", exc_info=True)
        error_message = str(e)
        if execution_id:
            update_benchmark_status(
                benchmark_run_id=benchmark_run_id,
                execution_id=execution_id,
                status=ExecutionStatus.VERIFICATION_FAILED,
                error_message=error_message,
            )
        programmatic_verification_result = VerificationResponse(
            score=-1.0,
            verification_type=verification_type,
            success=False,
            error=error_message,
        )
        return programmatic_verification_result


async def add_summary(
    result: VerificationResponse,
    task_definition: Task | None = None,
) -> VerificationResponse:
    modal_func = modal.Function.from_name(
        get_shortcut_runner_app_name(), "summarize_programmatic_score"
    )

    # Wrap Modal function to make it async callable
    async def summarize_handle(**kwargs):
        return await modal_func.remote.aio(**kwargs)

    return await add_ai_summary_to_result(
        result, summarize_handle, task_definition, timeout=900
    )
