"""Minimal SDK client for v1 benchmark API."""

import asyncio
import logging
import time
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class BenchmarkClient:
    """Minimal client for v1 benchmark API operations."""

    def __init__(
        self,
        base_url: str,
        username: str,
        environment_url: str,
    ):
        self.base_url = base_url.rstrip("/")
        self.environment_url = environment_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {username}"}
        self._client = httpx.Client(headers=self._headers, timeout=300.0)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self._client.close()

    def start_benchmark(
        self,
        agent_server_url: str,
        tags: list[str] | None = None,
        task_ids: list[str] | None = None,
        task_repeat_count: int = 1,
        verifiers: list[str] = ["accuracy_verification"],
        max_concurrent_sessions: int | None = None,
    ) -> dict[str, Any]:
        """Start a benchmark run.

        Args:
            agent_server_url: URL of the agent server to benchmark
            tags: List of tags to filter tasks (mutually exclusive with task_ids)
            task_ids: List of specific task IDs to run (mutually exclusive with tags)
            task_repeat_count: Number of times to repeat each task
            verifiers: List of verifier types to run
            max_concurrent_sessions: Maximum number of concurrent sessions (0 = unlimited)
        """
        # Build verifier_repeat_counts_per_task_repeat dict
        verifier_repeat_counts = {verifier: 1 for verifier in verifiers}

        if tags:
            data = {
                "agent_server_url": agent_server_url,
                "api_url": self.environment_url,
                "tags": tags,
                "task_repeat_count": task_repeat_count,
                "verifier_repeat_counts_per_task_repeat": verifier_repeat_counts,
            }
        elif task_ids:
            # Build TaskRun objects for each task_id
            task_runs = {}
            for task_id in task_ids:
                task_runs[task_id] = {
                    "task_id": task_id,
                    "task_repeat_count": task_repeat_count,
                    "verifier_repeat_counts_per_task_repeat": verifier_repeat_counts,
                }

            data = {
                "agent_server_url": agent_server_url,
                "api_url": self.environment_url,
                "task_runs": task_runs,
            }
        else:
            raise ValueError("Either tags or task_ids required")

        # Add max_concurrent_sessions if specified
        if max_concurrent_sessions is not None:
            data["max_concurrent_sessions"] = max_concurrent_sessions

        resp = self._client.post(f"{self.base_url}/v1/benchmark-runs/", json=data)
        resp.raise_for_status()
        return resp.json()

    def get_status(self, benchmark_run_id: str) -> dict[str, Any]:
        """Get benchmark run status and results."""
        resp = self._client.get(f"{self.base_url}/v1/benchmark-runs/{benchmark_run_id}")
        resp.raise_for_status()
        return resp.json()

    def get_task_detail(
        self,
        benchmark_run_id: str,
        task_id: str,
        include_trace: bool = False,
        include_verifications: bool = True,
    ) -> dict[str, Any]:
        """Get detailed execution for a specific task."""
        params = {
            "include_trace": include_trace,
            "include_verifications": include_verifications,
        }
        resp = self._client.get(
            f"{self.base_url}/v1/benchmark-runs/{benchmark_run_id}/{task_id}",
            params=params,
        )
        resp.raise_for_status()
        return resp.json()

    def download_file(self, file_path: str) -> bytes:
        """Download an output file."""
        path = file_path.lstrip("/data/").lstrip("data/")
        resp = self._client.get(f"{self.base_url}/files/{path}")
        resp.raise_for_status()
        return resp.content

    async def get_task_detail_async(
        self,
        client: httpx.AsyncClient,
        benchmark_run_id: str,
        task_id: str,
        include_trace: bool = False,
        include_verifications: bool = True,
    ) -> dict[str, Any]:
        """Get detailed execution for a specific task (async)."""
        params = {
            "include_trace": include_trace,
            "include_verifications": include_verifications,
        }
        resp = await client.get(
            f"{self.base_url}/v1/benchmark-runs/{benchmark_run_id}/{task_id}",
            params=params,
        )
        resp.raise_for_status()
        return resp.json()

    async def get_all_task_details(
        self,
        benchmark_run_id: str,
        task_ids: list[str],
        include_trace: bool = False,
        include_verifications: bool = True,
        max_concurrent: int = 10,
    ) -> dict[str, dict[str, Any]]:
        """
        Get detailed execution for multiple tasks in parallel.

        Args:
            benchmark_run_id: The benchmark run ID
            task_ids: List of task IDs to fetch
            include_trace: Include agent traces in response
            include_verifications: Include verification results
            max_concurrent: Maximum number of concurrent requests

        Returns:
            Dictionary mapping task_id to task details (successful fetches only)
        """
        async with httpx.AsyncClient(headers=self._headers, timeout=300.0) as client:
            semaphore = asyncio.Semaphore(max_concurrent)

            async def fetch_with_semaphore(
                task_id: str,
            ) -> tuple[str, dict[str, Any] | Exception]:
                async with semaphore:
                    try:
                        logger.info(f"Fetching details for task {task_id}")
                        detail = await self.get_task_detail_async(
                            client,
                            benchmark_run_id,
                            task_id,
                            include_trace=include_trace,
                            include_verifications=include_verifications,
                        )
                        return task_id, detail
                    except Exception as e:
                        logger.error(f"Failed to fetch details for task {task_id}: {e}")
                        return task_id, e

            # Fetch all tasks in parallel with return_exceptions=True
            results = await asyncio.gather(
                *[fetch_with_semaphore(task_id) for task_id in task_ids],
                return_exceptions=True,
            )

            # Filter out exceptions and return only successful fetches
            successful_results = {}
            for result in results:
                if isinstance(result, Exception):
                    logger.error(f"Task fetch failed with exception: {result}")
                    continue
                task_id, detail = result
                if not isinstance(detail, Exception):
                    successful_results[task_id] = detail

            return successful_results

    def wait_for_completion(
        self,
        benchmark_run_id: str,
        poll_interval: int = 30,
        warmup_seconds: int = 420,
        stall_timeout_seconds: int = 240,
    ) -> dict[str, Any]:
        """
        Poll until benchmark completes or stalls.

        Args:
            benchmark_run_id: The benchmark run ID
            poll_interval: Seconds between polls (default: 30)
            warmup_seconds: Time before checking for stalls (default: 420 = 7min)
            stall_timeout_seconds: Time without progress = stall (default: 240 = 4min)
        """
        start_time = time.time()
        last_progress_time = time.time()
        last_completed = 0

        while True:
            status = self.get_status(benchmark_run_id)
            current_status = status["status"]

            # Track progress
            task_runs = status.get("task_runs", {})
            total = len(task_runs)
            completed = sum(
                1 for task in task_runs.values() if task.get("status") == "completed"
            )

            # Check if progress was made
            if completed > last_completed:
                last_progress_time = time.time()
                last_completed = completed

            # Calculate time metrics
            elapsed = time.time() - start_time
            time_since_progress = time.time() - last_progress_time

            # Log progress with stall info
            if elapsed < warmup_seconds:
                remaining = warmup_seconds - elapsed
                logger.info(
                    f"Benchmark {benchmark_run_id}: {current_status} - "
                    f"{completed}/{total} tasks | Warmup: {remaining:.0f}s remaining"
                )
            else:
                logger.info(
                    f"Benchmark {benchmark_run_id}: {current_status} - "
                    f"{completed}/{total} tasks | No progress for {time_since_progress:.0f}s"
                )

            # Check if finished
            if current_status in ["completed", "failed", "cancelled"]:
                logger.info(f"Benchmark {benchmark_run_id} finished: {current_status}")
                return status

            # Check for stall (only after warmup)
            if (
                elapsed >= warmup_seconds
                and time_since_progress >= stall_timeout_seconds
            ):
                logger.warning(
                    f"Benchmark {benchmark_run_id} stalled - no progress for "
                    f"{stall_timeout_seconds}s. Treating as completion."
                )
                return status

            time.sleep(poll_interval)
