"""Delete endpoint for cancelling/deleting benchmark runs."""

import logging
from typing import Optional

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse
from fundamental_ocean import Ocean
from fundamental_ocean.models import BenchmarkRunStatus, ExecutionStatus

from benchmarking.service.api.v1.models import DeleteBenchmarkRunResponse
from benchmarking.service.auth import AuthenticationError, require_auth

logger = logging.getLogger(__name__)

router = APIRouter()


@router.delete("/{benchmark_run_id}", response_model=DeleteBenchmarkRunResponse)
async def delete_benchmark_run(
    benchmark_run_id: str,
    authorization: Optional[str] = Header(None),
):
    """
    Cancel/delete a benchmark run.

    This endpoint cancels a running benchmark run by:
    1. Marking all non-terminal executions as CANCELLED
    2. Updating the overall benchmark run status to CANCELLED
    3. Cancelling any running Modal functions (if applicable)

    Note: This performs a soft delete - the benchmark run record is preserved
    but marked as cancelled. Historical data is retained for auditing.

    **REST API Conventions:**
    - DELETE method for removing/cancelling resources
    - Path parameter for resource ID
    - Returns 200 with cancellation details on success
    - Returns 404 if resource not found
    - Returns 401 if not authenticated
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        cancelled_executions = 0
        cancelled_functions = 0

        with Ocean() as ocean:
            # Check if benchmark run exists
            benchmark_run = ocean.benchmark_runs.get_by_id(benchmark_run_id)
            if not benchmark_run:
                return JSONResponse(
                    status_code=404,
                    content={
                        "error": "Benchmark run not found",
                        "benchmark_run_id": benchmark_run_id,
                    },
                )

            # Check if already cancelled or completed
            if benchmark_run.status == BenchmarkRunStatus.CANCELLED:
                return DeleteBenchmarkRunResponse(
                    benchmark_run_id=benchmark_run_id,
                    status=BenchmarkRunStatus.CANCELLED.value,
                    cancelled_executions=0,
                    cancelled_functions=0,
                    message="Benchmark run was already cancelled",
                )

            # Mark all non-terminal executions as CANCELLED
            if benchmark_run.status_by_execution_id:
                execution_statuses = {}
                for (
                    exec_id,
                    current_status,
                ) in benchmark_run.status_by_execution_id.items():
                    # Handle both string and enum status values
                    if isinstance(current_status, str):
                        try:
                            status_enum = ExecutionStatus(current_status)
                        except ValueError:
                            continue
                    else:
                        status_enum = current_status

                    # Only update executions that aren't already in a terminal state
                    if not status_enum.is_terminal:
                        execution_statuses[exec_id] = ExecutionStatus.CANCELLED
                        cancelled_executions += 1

                # Use bulk update to mark all non-terminal executions as cancelled
                if execution_statuses:
                    ocean.status.bulk_update_execution_status(
                        benchmark_run_id=benchmark_run_id,
                        execution_statuses=execution_statuses,
                        overall_status=BenchmarkRunStatus.CANCELLED,
                    )
                else:
                    # No executions to update, just update overall status
                    ocean.status.update_benchmark_run_status(
                        benchmark_run_id=benchmark_run_id,
                        overall_status=BenchmarkRunStatus.CANCELLED,
                    )
            else:
                # No executions exist yet, just update overall status
                ocean.status.update_benchmark_run_status(
                    benchmark_run_id=benchmark_run_id,
                    overall_status=BenchmarkRunStatus.CANCELLED,
                )

        # Try to cancel Modal functions if they exist
        # Function IDs are stored in Ocean metadata
        function_ids_to_cancel = []

        if benchmark_run.metadata:
            ocean_metadata = benchmark_run.metadata
            # spawned_functions format (shortcut benchmarks)
            spawned_functions = ocean_metadata.get("spawned_functions", [])
            for f in spawned_functions:
                if isinstance(f, dict) and "function_id" in f:
                    function_ids_to_cancel.append(f["function_id"])
            # spawned_runs format (longcut benchmarks)
            spawned_runs = ocean_metadata.get("spawned_runs", [])
            for r in spawned_runs:
                if isinstance(r, dict) and "function_id" in r:
                    function_ids_to_cancel.append(r["function_id"])

        # Cancel each function using Modal's cancel() method
        if function_ids_to_cancel:
            logger.info(
                f"Attempting to cancel {len(function_ids_to_cancel)} Modal functions"
            )
            try:
                from modal import FunctionCall

                for function_id in function_ids_to_cancel:
                    try:
                        function_call = FunctionCall.from_id(function_id)
                        # Use terminate_containers=True to forcefully stop the container
                        # This ensures the function actually stops even if it's blocked
                        function_call.cancel(terminate_containers=True)
                        cancelled_functions += 1
                        logger.info(f"Cancelled Modal function: {function_id}")
                    except Exception as e:
                        logger.warning(
                            f"Failed to cancel Modal function {function_id}: {e}"
                        )

            except ImportError as e:
                logger.warning(f"Modal not available for cancellation: {e}")
        else:
            logger.info(f"No Modal function IDs found to cancel for {benchmark_run_id}")

        logger.info(
            f"Cancelled benchmark run {benchmark_run_id}: "
            f"{cancelled_executions} executions, {cancelled_functions} Modal functions"
        )

        return DeleteBenchmarkRunResponse(
            benchmark_run_id=benchmark_run_id,
            status=BenchmarkRunStatus.CANCELLED.value,
            cancelled_executions=cancelled_executions,
            cancelled_functions=cancelled_functions,
            message=f"Successfully cancelled benchmark run with {cancelled_executions} executions",
        )

    except Exception as e:
        logger.error(
            f"Error deleting benchmark run {benchmark_run_id}: {e}", exc_info=True
        )
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to delete benchmark run", "detail": str(e)},
        )
