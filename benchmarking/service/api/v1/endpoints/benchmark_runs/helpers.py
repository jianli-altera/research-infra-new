"""Helper functions for benchmark run endpoints."""

from typing import Any, Dict, List, Optional, Tuple

from fundamental_ocean.models import BenchmarkRunStatus, ExecutionStatus


def compute_missing_execution_status(
    run_status: Optional[BenchmarkRunStatus],
    missing_count: int,
    existing_cancelled_count: int = 0,
) -> Tuple[ExecutionStatus, Dict[str, int]]:
    """
    Determine status and summary for missing executions based on run status.

    When executions are expected but not found in the database, this function
    determines whether they should be marked as "cancelled" (if the run was
    cancelled) or "not_started" (if the run is still active or completed).

    Args:
        run_status: Current status of the benchmark run (BenchmarkRunStatus enum or None)
        missing_count: Number of executions that are missing/unaccounted for
        existing_cancelled_count: Existing count of cancelled executions (for aggregation)

    Returns:
        Tuple of (execution_status, summary_dict) where:
        - execution_status: ExecutionStatus.CANCELLED or ExecutionStatus.NOT_STARTED
        - summary_dict: {status_name: count} for the missing executions

    Examples:
        >>> compute_missing_execution_status(BenchmarkRunStatus.CANCELLED, 5, 0)
        (ExecutionStatus.CANCELLED, {"cancelled": 5})

        >>> compute_missing_execution_status(BenchmarkRunStatus.RUNNING, 3, 0)
        (ExecutionStatus.NOT_STARTED, {"not_started": 3})
    """
    if run_status == BenchmarkRunStatus.CANCELLED:
        # Run was cancelled - missing executions are also cancelled
        return ExecutionStatus.CANCELLED, {
            ExecutionStatus.CANCELLED.value: existing_cancelled_count + missing_count
        }
    else:
        # Run is active/completed - missing executions haven't started yet
        return ExecutionStatus.NOT_STARTED, {
            ExecutionStatus.NOT_STARTED.value: missing_count
        }


def extract_created_by(metadata: dict) -> Optional[str]:
    """Extract username from metadata.

    Looks for 'username' key in metadata.

    Args:
        metadata: Dictionary containing metadata

    Returns:
        Username string if found, None otherwise
    """
    if not metadata:
        return None
    return metadata.get("username")


def calculate_execution_statistics(
    executions: List, run, status_by_execution_id: Optional[Dict[str, str]]
) -> Dict[str, Any]:
    """Calculate aggregated statistics from executions.

    Args:
        executions: List of execution objects
        run: Benchmark run object
        status_by_execution_id: Map of execution ID to status

    Returns:
        Dictionary containing:
        - execution_summary: Count of executions by status
        - avg_score: Average verification score
        - min_score: Minimum verification score
        - max_score: Maximum verification score
        - earliest_start: Earliest execution start time
        - latest_end: Latest execution end time
        - total_duration: Total duration across all executions
    """
    execution_summary = {}
    verification_scores = []
    start_times = []
    end_times = []
    total_duration = 0.0

    for execution in executions:
        # Get execution status
        exec_dict = (
            execution.model_dump() if hasattr(execution, "model_dump") else execution
        )

        # Count by status
        if status_by_execution_id and exec_dict.get("id"):
            status = status_by_execution_id.get(exec_dict["id"], "unknown")
            execution_summary[status] = execution_summary.get(status, 0) + 1

        # Collect verification scores
        if (
            hasattr(execution, "avg_verification_score")
            and execution.avg_verification_score is not None
        ):
            verification_scores.append(execution.avg_verification_score)

        # Collect timing information
        if exec_dict.get("started_at"):
            start_times.append(exec_dict["started_at"])
        if exec_dict.get("ended_at"):
            end_times.append(exec_dict["ended_at"])
        if exec_dict.get("duration_ms") is not None:
            total_duration += exec_dict["duration_ms"]

    # Calculate aggregate scores
    avg_score = (
        sum(verification_scores) / len(verification_scores)
        if verification_scores
        else None
    )
    min_score = min(verification_scores) if verification_scores else None
    max_score = max(verification_scores) if verification_scores else None

    # Get earliest/latest times
    earliest_start = min(start_times) if start_times else None
    latest_end = max(end_times) if end_times else None

    return {
        "execution_summary": execution_summary,
        "avg_score": avg_score,
        "min_score": min_score,
        "max_score": max_score,
        "earliest_start": earliest_start,
        "latest_end": latest_end,
        "total_duration": total_duration,
    }
