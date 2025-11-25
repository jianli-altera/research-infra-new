"""Distributed concurrency control for benchmark runs using Modal primitives."""

import asyncio
import secrets
import time
from typing import Optional

import modal
from fundamental_ocean import Ocean


class BenchmarkRunSemaphore:
    """
    Distributed semaphore for controlling concurrent task execution per benchmark run.

    Uses Modal's distributed Dict with slot reservation pattern to coordinate across
    containers. Each benchmark run gets its own semaphore with a configurable limit.

    Implementation uses skip_if_exists for atomic slot reservation, eliminating race
    conditions that could occur with separate get/put operations.
    """

    def __init__(
        self,
        benchmark_run_id: str,
        max_concurrent: Optional[int] = None,
        slot_timeout: float = 3600.0,
    ):
        """
        Initialize semaphore for a benchmark run.

        Args:
            benchmark_run_id: Unique ID for the benchmark run
            max_concurrent: Maximum concurrent tasks (None = unlimited)
            slot_timeout: Time in seconds before a slot expires (default: 1 hour)

        Raises:
            ValueError: If max_concurrent is not None and is less than 1
        """
        # Validate max_concurrent to prevent hanging with empty range
        if max_concurrent is not None and max_concurrent < 1:
            raise ValueError(
                f"max_concurrent must be None (unlimited) or >= 1, got {max_concurrent}"
            )

        self.benchmark_run_id = benchmark_run_id
        self.max_concurrent = max_concurrent
        self.slot_timeout = slot_timeout
        self.acquired_slot_id: Optional[int] = None
        self.task_id = secrets.token_hex(8)  # Unique ID for this task
        self.function_call_id: Optional[str] = None  # Modal function call ID

    @staticmethod
    def from_benchmark_run_id(benchmark_run_id: str) -> "BenchmarkRunSemaphore":
        """
        Create a semaphore by looking up the benchmark run's max_concurrent_sessions.

        Args:
            benchmark_run_id: Unique ID for the benchmark run

        Returns:
            BenchmarkRunSemaphore instance
        """
        max_concurrent = None
        try:
            with Ocean() as ocean:
                benchmark_run = ocean.benchmark_runs.get_by_id(benchmark_run_id)
                if benchmark_run and benchmark_run.metadata:
                    max_concurrent = benchmark_run.metadata.get(
                        "max_concurrent_sessions"
                    )
        except Exception as e:
            print(
                f"Warning: Could not fetch max_concurrent_sessions for {benchmark_run_id}: {e}"
            )

        return BenchmarkRunSemaphore(benchmark_run_id, max_concurrent)

    def _slot_key(self, slot_id: int) -> str:
        """Generate the dict key for a specific slot."""
        return f"slot:{self.benchmark_run_id}:{slot_id}"

    async def _try_acquire_slot(self, semaphore_dict: modal.Dict, slot_id: int) -> bool:
        """
        Try to acquire a specific slot atomically using skip_if_exists.

        Args:
            semaphore_dict: The Modal Dict instance
            slot_id: The slot number to try to acquire

        Returns:
            True if slot was acquired, False if already taken
        """
        slot_key = self._slot_key(slot_id)

        # Get current function call ID if running inside Modal
        try:
            self.function_call_id = modal.current_function_call_id()
        except Exception:
            # Not running in Modal context, that's okay
            self.function_call_id = None

        slot_value = {
            "task_id": self.task_id,
            "function_call_id": self.function_call_id,
            "acquired_at": time.time(),
            "expires_at": time.time() + self.slot_timeout,
        }

        try:
            # Use skip_if_exists for atomic test-and-set
            was_inserted = semaphore_dict.put(slot_key, slot_value, skip_if_exists=True)
            return was_inserted
        except Exception as e:
            print(f"Warning: Failed to acquire slot {slot_id}: {e}")
            return False

    def _is_function_still_running(self, function_call_id: str) -> bool:
        """
        Check if a Modal function is still running using its function call ID.

        Args:
            function_call_id: The Modal function call ID to check

        Returns:
            True if function is still running, False if completed/failed/not found
        """
        if not function_call_id:
            return True  # No ID to check, assume still running

        try:
            # Get the FunctionCall object from ID
            function_call = modal.FunctionCall.from_id(function_call_id)

            # Try to get result with timeout=0 (non-blocking poll)
            try:
                function_call.get(timeout=0)
                # If get() succeeds, function completed successfully
                return False
            except TimeoutError:
                # Function still running
                return True
            except Exception:
                # Any other exception (failed, expired, etc.) = not running
                return False

        except Exception as e:
            # Error checking status, assume not running to allow cleanup
            print(
                f"Warning: Could not check function status for {function_call_id}: {e}"
            )
            return False

    async def _cleanup_expired_slots(self, semaphore_dict: modal.Dict) -> None:
        """
        Clean up expired slots to prevent deadlock from crashed tasks.

        This checks both:
        1. Time-based expiration (slot held too long)
        2. Function completion status (using Modal FunctionCall API)

        This is a best-effort operation - if it fails, slots will naturally
        expire and be reclaimed on the next acquisition attempt.
        """
        if self.max_concurrent is None:
            return

        current_time = time.time()

        try:
            for slot_id in range(self.max_concurrent):
                slot_key = self._slot_key(slot_id)
                try:
                    slot_value = semaphore_dict.get(slot_key)
                    if not slot_value:
                        continue

                    should_cleanup = False
                    cleanup_reason = ""

                    # Check 1: Time-based expiration
                    if slot_value.get("expires_at", 0) < current_time:
                        should_cleanup = True
                        cleanup_reason = "expired"

                    # Check 2: Function completion status (proactive cleanup)
                    elif slot_value.get("function_call_id"):
                        function_call_id = slot_value["function_call_id"]
                        if not self._is_function_still_running(function_call_id):
                            should_cleanup = True
                            cleanup_reason = "function completed/failed"

                    if should_cleanup:
                        semaphore_dict.pop(slot_key, None)
                        print(
                            f"🧹 Cleaned up slot {slot_id} for {self.benchmark_run_id} ({cleanup_reason})"
                        )

                except KeyError:
                    # Slot doesn't exist, that's fine
                    pass
                except Exception as e:
                    # Don't let cleanup errors block acquisition
                    print(f"Warning: Error cleaning slot {slot_id}: {e}")
        except Exception as e:
            print(f"Warning: Error during slot cleanup: {e}")

    async def acquire(self, timeout: float = 3600.0) -> bool:
        """
        Acquire a slot in the semaphore. Blocks until a slot is available or timeout.

        Uses atomic slot reservation to prevent race conditions. Each slot is a
        separate dict entry, and acquisition uses skip_if_exists for atomicity.

        Args:
            timeout: Maximum seconds to wait for a slot

        Returns:
            True if acquired, False if timed out
        """
        # If no limit, always succeed immediately
        if self.max_concurrent is None:
            return True

        start_time = time.time()

        # Get Modal distributed dict
        semaphore_dict = modal.Dict.from_name(
            "benchmark-semaphores", create_if_missing=True, environment_name="main"
        )

        # Try to acquire a slot
        while True:
            try:
                # First, try to clean up any expired slots
                await self._cleanup_expired_slots(semaphore_dict)

                # Try to acquire any available slot
                for slot_id in range(self.max_concurrent):
                    # Check if slot should be reclaimed (expired or function completed)
                    slot_key = self._slot_key(slot_id)
                    try:
                        slot_value = semaphore_dict.get(slot_key)
                        if slot_value:
                            # Check time-based expiration
                            if slot_value.get("expires_at", 0) < time.time():
                                semaphore_dict.pop(slot_key, None)
                            # Check function completion status
                            elif slot_value.get("function_call_id"):
                                if not self._is_function_still_running(
                                    slot_value["function_call_id"]
                                ):
                                    semaphore_dict.pop(slot_key, None)
                    except KeyError:
                        # Slot doesn't exist, we can try to acquire it
                        pass

                    # Try to acquire this slot atomically
                    if await self._try_acquire_slot(semaphore_dict, slot_id):
                        self.acquired_slot_id = slot_id
                        print(
                            f"✓ Acquired slot {slot_id}/{self.max_concurrent - 1} for {self.benchmark_run_id} (task: {self.task_id})"
                        )
                        return True

                # No slots available, check timeout
                if time.time() - start_time > timeout:
                    print(
                        f"✗ Semaphore acquire timeout for {self.benchmark_run_id} (task: {self.task_id})"
                    )
                    return False

                # Wait before retrying
                await asyncio.sleep(1.0)

            except Exception as e:
                print(f"Warning: Semaphore acquire error: {e}")
                # On error, allow through (fail open)
                return True

    def release(self):
        """Release the acquired slot in the semaphore."""
        # If no limit or no slot acquired, nothing to release
        if self.max_concurrent is None or self.acquired_slot_id is None:
            return

        try:
            semaphore_dict = modal.Dict.from_name(
                "benchmark-semaphores", create_if_missing=True, environment_name="main"
            )

            slot_key = self._slot_key(self.acquired_slot_id)

            # Verify we're releasing our own slot
            try:
                slot_value = semaphore_dict.get(slot_key)
                if slot_value and slot_value.get("task_id") != self.task_id:
                    print(
                        f"⚠️ Warning: Task {self.task_id} tried to release slot {self.acquired_slot_id} owned by {slot_value.get('task_id')}"
                    )
                    return
            except KeyError:
                # Slot already released or expired, that's fine
                pass

            # Release the slot
            semaphore_dict.pop(slot_key, None)
            print(
                f"✓ Released slot {self.acquired_slot_id}/{self.max_concurrent - 1} for {self.benchmark_run_id} (task: {self.task_id})"
            )
            self.acquired_slot_id = None

        except Exception as e:
            print(f"Warning: Semaphore release error: {e}")

    async def __aenter__(self):
        """Async context manager entry."""
        acquired = await self.acquire()
        if not acquired:
            raise TimeoutError(
                f"Failed to acquire semaphore for {self.benchmark_run_id}"
            )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        self.release()
        return False
