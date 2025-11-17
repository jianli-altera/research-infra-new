"""Base monitoring utilities for benchmark runs."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from data.src.core.config import COMPLETION_THRESHOLD

from ..benchmark_api.client import BenchmarkAPIClient
from .api_helpers import get_api_client
from .exceptions import APIError
from .logger import setup_logger

logger = setup_logger("utils.monitor")


@dataclass
class ProgressTracker:
    """Tracks progress state and detects stalls."""

    warmup_seconds: int = 420  # 7 minutes warmup before checking for stalls
    stall_timeout_seconds: int = 240  # 4 minutes with no progress = stall

    start_time: float = field(default_factory=time.time)
    last_progress_time: float = field(default_factory=time.time)
    last_completed_count: int = 0
    last_failed_count: int = 0

    def update(self, completed: int, failed: int) -> None:
        """Update progress state. Records time if progress was made."""
        current_finished = completed + failed
        previous_finished = self.last_completed_count + self.last_failed_count

        if current_finished > previous_finished:
            # Progress made
            self.last_progress_time = time.time()
            self.last_completed_count = completed
            self.last_failed_count = failed

    def is_stalled(self) -> bool:
        """Check if run is stalled (no progress after warmup period)."""
        elapsed = time.time() - self.start_time

        # Don't check for stalls during warmup
        if elapsed < self.warmup_seconds:
            return False

        # Check if we've been stuck for too long
        time_since_progress = time.time() - self.last_progress_time
        return time_since_progress >= self.stall_timeout_seconds

    def get_status_message(self) -> str:
        """Get human-readable status message."""
        elapsed = time.time() - self.start_time
        time_since_progress = time.time() - self.last_progress_time

        if elapsed < self.warmup_seconds:
            remaining_warmup = self.warmup_seconds - elapsed
            return f"Warmup: {remaining_warmup:.0f}s remaining"
        else:
            return f"No progress for {time_since_progress:.0f}s (stall at {self.stall_timeout_seconds}s)"


async def get_run_status(
    run_id: str,
    api_client: BenchmarkAPIClient | None = None,
) -> dict:
    """
    Get run status from API.

    Args:
        run_id: Run ID from benchmark run
        api_client: Optional API client (will create if not provided)

    Returns:
        {
            "run_id": "run_123",
            "status": "running",  # running, completed, failed, pending
            "completed": 8,
            "failed": 2,
            "total": 10,
            "current_task": "income_statement_02",
            "errors": []
        }

    Raises:
        APIError: Failed to get status
    """
    try:
        async with get_api_client(api_client) as client:
            result = await client.get_run_status(run_id)

            # Use normalized fields from client
            total = result.get("total", 0)
            completed = result.get("completed", 0)
            failed = result.get("failed", 0)

            # Determine status
            # Consider complete when threshold of tasks are finished (completed + failed)
            # Don't wait for stragglers or hung tasks
            finished = completed + failed  # Both completed and failed are "done"
            completion_ratio = finished / total if total > 0 else 0

            if completion_ratio >= COMPLETION_THRESHOLD:
                status = "completed"
            elif finished > 0:
                status = "running"
            elif finished == 0 and total > 0:
                status = "pending"
            else:
                status = "unknown"

            # Try to infer current task from metadata
            current_task = None
            if "metadata" in result and "spawned_functions" in result["metadata"]:
                spawned = result["metadata"]["spawned_functions"]
                if spawned and completed < len(spawned):
                    current_task = spawned[completed].get("task_id")

            errors = result.get("errors", [])

            return {
                "run_id": run_id,
                "status": status,
                "completed": completed,
                "failed": failed,
                "total": total,
                "current_task": current_task,
                "errors": errors,
            }

    except APIError:
        raise
    except Exception as e:
        raise APIError(f"Failed to get status for run {run_id}: {e}") from e


async def wait_for_run_completion(
    run_id: str,
    poll_interval: int = 30,
    callback: Callable[[dict[str, Any]], None] | None = None,
    api_client: BenchmarkAPIClient | None = None,
    logger_name: str | None = None,
    warmup_seconds: int = 420,  # 7 minutes
    stall_timeout_seconds: int = 240,  # 4 minutes
) -> dict:
    """
    Poll until run completes or stalls.

    Monitors progress and terminates if no progress is made after warmup period.

    Args:
        run_id: Run ID
        poll_interval: Seconds between polls
        callback: Optional callback(status) for progress updates
        api_client: Optional API client (will create if not provided)
        logger_name: Optional logger name for custom logging
        warmup_seconds: Time to wait before checking for stalls (default: 7 min)
        stall_timeout_seconds: Time without progress before terminating (default: 4 min)

    Returns:
        {
            "run_id": "run_123",
            "status": "completed",
            "completed": 10,
            "total": 10,
            "errors": []
        }

    Raises:
        APIError: Failed to poll status or run stalled
    """
    run_logger = setup_logger(logger_name) if logger_name else logger

    run_logger.info(f"Waiting for run {run_id} to complete")
    run_logger.info(f"Poll interval: {poll_interval}s")
    run_logger.info(f"Stall detection: {warmup_seconds}s warmup, {stall_timeout_seconds}s timeout")

    # Initialize progress tracker
    tracker = ProgressTracker(
        warmup_seconds=warmup_seconds,
        stall_timeout_seconds=stall_timeout_seconds,
    )

    try:
        async with get_api_client(api_client) as client:
            while True:
                status = await get_run_status(run_id, api_client=client)

                # Update progress tracker
                completed = status["completed"]
                failed = status.get("failed", 0)
                tracker.update(completed, failed)

                # Call callback if provided
                if callback:
                    try:
                        if asyncio.iscoroutinefunction(callback):
                            await callback(status)
                        else:
                            callback(status)
                    except Exception as e:
                        run_logger.warning(f"Callback error: {e}")

                # Log progress with stall info
                total = status["total"]
                status_str = status["status"]
                progress_msg = tracker.get_status_message()
                run_logger.info(
                    f"Run {run_id}: {status_str} - {completed}/{total} completed | {progress_msg}"
                )

                # Check if complete
                if status_str in ["completed", "failed", "finished"]:
                    run_logger.info(f"Run {run_id} finished with status: {status_str}")
                    return status

                # Check for stall
                if tracker.is_stalled():
                    run_logger.warning(
                        f"Run {run_id} - no progress for {stall_timeout_seconds}s after warmup. Treating as completion."
                    )
                    # Return current status as success instead of raising error
                    # This allows workflow to continue when all completable tasks are done
                    return status

                # Wait before next poll
                await asyncio.sleep(poll_interval)

    except APIError:
        raise
    except Exception as e:
        raise APIError(f"Error waiting for run {run_id}: {e}") from e
