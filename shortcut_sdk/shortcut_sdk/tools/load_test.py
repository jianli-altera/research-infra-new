"""Load testing functionality for concurrent query verification tests."""

import concurrent.futures
from typing import Any

from pydantic import BaseModel

from shortcut_sdk.config import WorkbookClientConfig
from shortcut_sdk.tools.task_runner import TaskResult, run_task
from shortcut_sdk.utils import AVAILABLE_TASK_IDS


class LoadTestResult(BaseModel):
    """Result from a single load test."""

    test_num: int
    task_id: str
    success: bool
    verified: bool | None = None
    score: float | None = None
    session_id: str | None = None
    query_id: str | None = None
    duration_ms: int | None = None
    test_dir: str | None = None
    error: str | None = None

    @classmethod
    def from_task_result(cls, test_num: int, task_result: TaskResult) -> "LoadTestResult":
        """Create LoadTestResult from TaskResult."""
        return cls(
            test_num=test_num,
            task_id=task_result.task_id,
            success=task_result.success,
            verified=task_result.verified,
            score=task_result.score,
            session_id=task_result.session_id,
            query_id=task_result.query_id,
            duration_ms=task_result.duration_ms,
            test_dir=task_result.output_file,
            error=task_result.error,
        )


def run_load_test(
    client_config: WorkbookClientConfig,
    benchmark_api_url: str,
    verification_api_url: str,
    count: int = 20,
    task_ids: list[str] | None = None,
    agent_run_timeout: int = 300,
    data_dir: str | None = None,
    max_workers: int = 40,
    api_key: str | None = None,
) -> list[LoadTestResult]:
    """
    Run concurrent query verification load tests.

    This orchestrates multiple concurrent task runs using the composable run_task() function.
    Each test runs independently in parallel.

    Args:
        client_config: WorkbookClientConfig for creating clients
        benchmark_api_url: URL of the benchmark API
        verification_api_url: URL of the verification API
        count: Number of concurrent tests to run
        task_ids: List of task IDs to test (defaults to all available)
        agent_run_timeout: Maximum time for query completion in seconds
        data_dir: Optional directory to save test data
        max_workers: Maximum number of concurrent workers
        api_key: Optional API key for authentication

    Returns:
        List of LoadTestResult objects

    Example:
        >>> config = WorkbookClientConfig(base_url="http://localhost:3000/api")
        >>> results = run_load_test(
        ...     client_config=config,
        ...     benchmark_api_url="http://localhost:8000",
        ...     verification_api_url="http://localhost:8000",
        ...     count=5,
        ...     task_ids=["type_1"]
        ... )
        >>> verified = [r for r in results if r.verified]
        >>> print(f"Verified: {len(verified)}/{len(results)}")
    """
    if task_ids is None:
        task_ids = AVAILABLE_TASK_IDS

    # Validate task IDs
    invalid_tasks = [tid for tid in task_ids if tid not in AVAILABLE_TASK_IDS]
    if invalid_tasks:
        raise ValueError(f"Invalid task IDs: {invalid_tasks}. Valid tasks: {AVAILABLE_TASK_IDS}")

    print(f"=== Load Test: {count} Concurrent Query Verification Tests ===")
    print(f"Tasks: {', '.join(task_ids)}\n")

    if data_dir:
        print(f"Using data directory: {data_dir}\n")

    # Prepare test arguments
    test_args: list[tuple[int, str]] = []
    for i in range(count):
        task_id = task_ids[i % len(task_ids)]
        test_args.append((i + 1, task_id))

    print(f"Running {count} tests concurrently...\n")

    # Run tests in parallel using the composable run_task() function
    results: list[LoadTestResult] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all tasks
        future_to_test: dict[Any, tuple[int, str]] = {}
        for test_num, task_id in test_args:
            future = executor.submit(
                run_task,
                client_config=client_config,
                benchmark_api_url=benchmark_api_url,
                task_id=task_id,
                verification_api_url=verification_api_url,
                timeout=agent_run_timeout,
                save_output=bool(data_dir),
                output_dir=data_dir,
                verbose=True,
                api_key=api_key,
            )
            future_to_test[future] = (test_num, task_id)

        # Collect results as they complete
        for future in concurrent.futures.as_completed(future_to_test):
            test_num, task_id = future_to_test[future]
            try:
                task_result = future.result()
                load_result = LoadTestResult.from_task_result(test_num, task_result)
                results.append(load_result)
            except Exception as e:
                # Handle unexpected errors
                print(f"[Test {test_num}] [{task_id}] Unexpected error: {e}")
                results.append(
                    LoadTestResult(
                        test_num=test_num,
                        task_id=task_id,
                        success=False,
                        error=str(e),
                    )
                )

    # Sort results by test number
    results.sort(key=lambda r: r.test_num)

    return results


def print_load_test_summary(
    results: list[LoadTestResult],
    total_duration_seconds: float,
    data_dir: str | None = None,
) -> None:
    """
    Print a summary of load test results.

    Args:
        results: List of LoadTestResult objects
        total_duration_seconds: Total test duration in seconds
        data_dir: Data directory path if used
    """
    print("\n" + "=" * 50)
    print("SUMMARY")
    print("=" * 50)

    successful = [r for r in results if r.success]
    failed = [r for r in results if not r.success]
    verified = [r for r in results if r.success and r.verified]

    print(f"Total tests: {len(results)}")
    print(f"Successful: {len(successful)}")
    print(f"Failed: {len(failed)}")
    print(f"Verified: {len(verified)}")

    if successful:
        avg_duration = sum(r.duration_ms or 0 for r in successful) / len(successful)
        print(f"Average query duration: {avg_duration:.0f}ms")

    print(f"Total test duration: {total_duration_seconds:.2f}s")

    # Task breakdown
    task_ids = list(set(r.task_id for r in results))
    if len(task_ids) > 1:
        print("\nResults by task:")
        for task_id in task_ids:
            task_results = [r for r in results if r.task_id == task_id]
            task_verified = [r for r in task_results if r.success and r.verified]
            task_scores = [r.score for r in task_results if r.success and r.score is not None]

            score_info = ""
            if task_scores:
                if len(task_scores) == 1:
                    score_info = f" (score: {task_scores[0]:.2f})"
                else:
                    avg_score = sum(task_scores) / len(task_scores)
                    min_score = min(task_scores)
                    max_score = max(task_scores)
                    score_info = (
                        f" (scores: avg={avg_score:.2f}, min={min_score:.2f}, max={max_score:.2f})"
                    )

            print(f"  {task_id}: {len(task_verified)}/{len(task_results)} verified{score_info}")

    # Detailed results
    if successful:
        print("\nDetailed verification results:")
        for r in [r for r in results if r.success]:
            verified_text = "✓" if r.verified else "✗"
            score_text = f" score: {r.score:.2f}" if r.score is not None else ""
            print(
                f"  Test {r.test_num} [{r.task_id}]: {verified_text} "
                f"{'verified' if r.verified else 'not verified'}{score_text}"
            )

    if failed:
        print("\nFailed tests:")
        for r in failed:
            print(f"  Test {r.test_num} [{r.task_id}]: {r.error}")

    # Saved data summary
    if data_dir:
        saved_tests = [r for r in results if r.test_dir]
        if saved_tests:
            print(f"\nSaved test data: {len(saved_tests)}/{len(results)} tests")
            print(f"Data directory: {data_dir}")
            print("Each test directory contains: input file, output file, and metadata.json")

    print("\n✅ Load test completed!")
