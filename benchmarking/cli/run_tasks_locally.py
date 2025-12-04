#!/usr/bin/env python3
"""Fetch tasks from benchmark API and run them locally in parallel.

This script fetches benchmark tasks from the API (filtered by tags) and runs them
locally in parallel using the benchmarking SDK runner. It tracks success/failure
and saves results to both JSON and a directory structure with output files.

Usage:
    uv run -m benchmarking.scripts.run_tasks_locally --tags pv_release_v21 --max-concurrent 50
"""

import argparse
import asyncio
import json
import logging
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

from benchmarking.runners.sdk_runner import SdkRunner
from data.src.core.benchmark_api.client import BenchmarkAPIClient

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Default configuration
DEFAULT_BENCHMARK_API_URL = (
    "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
)
DEFAULT_EXECUTOR_URL = (
    "https://fairies-dev--spreadsheet-session-api-session-api.modal.run/"
)
DEFAULT_ENVIRONMENT_URL = "https://staging.tryshortcut.ai"
DEFAULT_AGENT_URL = "https://staging-agent.fundamentalresearch.ai"
DEFAULT_MAX_CONCURRENT = 10
DEFAULT_TIMEOUT_SECONDS = 2700  # 45 minutes


async def fetch_tasks(
    api_url: str,
    tags: list[str],
) -> list[dict[str, Any]]:
    """Fetch tasks from the benchmark API filtered by tags.

    Args:
        api_url: Base URL for the benchmark API
        tags: List of tags to filter tasks

    Returns:
        List of task dictionaries
    """
    logger.info(f"Fetching tasks with tags: {tags}")

    async with BenchmarkAPIClient(
        base_url=api_url,
    ) as client:
        result = await client.get_tasks(
            filter_tags=tags,
            page_size=500,
            require_all_tags=False,  # OR logic for multiple tags
        )

        tasks = result.get("tests", [])
        logger.info(f"Found {len(tasks)} tasks")
        return tasks


async def run_task(
    runner: SdkRunner,
    task: dict[str, Any],
    output_dir: Path,
    semaphore: asyncio.Semaphore,
    api_client: BenchmarkAPIClient,
    quiet: bool = False,
    task_counter: dict[str, int] = None,
    total_tasks: int = 0,
) -> dict[str, Any]:
    """Run a single task and return the result.

    Args:
        runner: SDK runner instance
        task: Task dictionary from API
        output_dir: Directory to save output files
        semaphore: Semaphore for concurrency control
        api_client: Benchmark API client for downloading files
        quiet: If True, show only progress counter
        task_counter: Shared dict to track completed tasks
        total_tasks: Total number of tasks

    Returns:
        Dictionary with task result information
    """
    async with semaphore:
        task_id = task.get("task_id", "unknown")
        user_query = task.get("user_query") or task.get("description", "")

        logger.info(f"Starting task {task_id}")

        # Create output directory for this task
        task_output_dir = output_dir / task_id
        task_output_dir.mkdir(parents=True, exist_ok=True)

        try:
            # Download initial file from API
            initial_files = task.get("initial_file", [])
            if not initial_files:
                raise ValueError(f"No initial files found for task {task_id}")

            initial_file_path = (
                initial_files[0] if isinstance(initial_files, list) else initial_files
            )

            # Download to local directory
            initial_file_local = task_output_dir / "initial_file.xlsx"
            logger.info(f"Downloading initial file: {initial_file_path}")
            content = await api_client.download_file("/data" + initial_file_path)
            initial_file_local.write_bytes(content)

            # Prepare supplementary file URLs if any
            supplementary_files = task.get("supplementary_files", [])
            supplementary_urls = []
            for file_path in supplementary_files:
                # Convert file paths to HTTP URLs for browser access
                # The file_path from API may have /data/ prefix or not
                clean_path = file_path.lstrip("/")
                if clean_path.startswith("data/"):
                    clean_path = clean_path[5:]
                file_url = f"{DEFAULT_BENCHMARK_API_URL}/files/data/{clean_path}"
                supplementary_urls.append(file_url)

            # Run the task in a thread to avoid blocking the event loop
            # The SDK runner uses synchronous HTTP (requests) and time.sleep(),
            # so we need to run it in a thread pool for true parallelism
            def run_blocking():
                """Run the async runner.run() in a synchronous context for threading."""
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    return loop.run_until_complete(
                        runner.run(
                            user_query=user_query,
                            input_file=str(initial_file_local),
                            supplementary_file_urls=supplementary_urls,
                            output_dir=str(task_output_dir),
                            task_name=task_id,
                            client_id=f"local_run:{task_id}",
                        )
                    )
                finally:
                    loop.close()

            result = await asyncio.to_thread(run_blocking)

            # Build result summary
            task_result = {
                "task_id": task_id,
                "success": result.success,
                "user_query": user_query,
                "time_ms": result.total_time_ms,
                "output_file": result.output_file,
                "share_link": result.share_link,
                "modal_volume_url": result.modal_volume_url,
                "session_id": getattr(result, "session_id", None),
                "query_id": getattr(result, "query_id", None),
                "error": result.error,
                "console_errors": result.console_errors,
            }

            if result.success:
                logger.info(
                    f"✓ Task {task_id} completed successfully in {result.total_time_ms:.0f}ms"
                )
            else:
                logger.error(f"✗ Task {task_id} failed: {result.error}")

            # Update progress counter in quiet mode
            if quiet and task_counter is not None:
                task_counter["completed"] += 1
                status_icon = "✓" if result.success else "✗"
                print(
                    f"[{task_counter['completed']}/{total_tasks}] {status_icon} {task_id}"
                )

            return task_result

        except Exception as e:
            # Capture comprehensive error information
            error_msg = str(e) or repr(e)  # Fallback to repr if str is empty
            error_type = type(e).__name__
            error_traceback = traceback.format_exc()

            logger.error(f"✗ Task {task_id} raised {error_type}: {error_msg}")
            logger.debug(f"Traceback:\n{error_traceback}")

            # Update progress counter in quiet mode
            if quiet and task_counter is not None:
                task_counter["completed"] += 1
                print(f"[{task_counter['completed']}/{total_tasks}] ✗ {task_id}")

            return {
                "task_id": task_id,
                "success": False,
                "user_query": user_query,
                "error": error_msg,
                "error_type": error_type,
                "error_traceback": error_traceback,
                "exception": True,
                "session_id": None,
                "query_id": None,
            }


async def run_tasks_parallel(
    tasks: list[dict[str, Any]],
    executor_url: str,
    output_dir: Path,
    max_concurrent: int = DEFAULT_MAX_CONCURRENT,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    quiet: bool = False,
) -> dict[str, Any]:
    """Run multiple tasks in parallel with concurrency control.

    Args:
        tasks: List of task dictionaries
        executor_url: SpreadJS executor URL
        output_dir: Directory to save output files
        max_concurrent: Maximum number of concurrent tasks
        timeout_seconds: Timeout for each task
        quiet: If True, show only progress counter

    Returns:
        Dictionary with aggregated results
    """
    logger.info(f"Running {len(tasks)} tasks with max concurrency: {max_concurrent}")

    # Initialize progress counter for quiet mode
    task_counter = {"completed": 0} if quiet else None
    total_tasks = len(tasks)

    # Initialize runner
    runner = SdkRunner(
        executor_url=executor_url,
        environment_url=DEFAULT_ENVIRONMENT_URL,
        agent_url=DEFAULT_AGENT_URL,
        timeout_seconds=timeout_seconds,
    )

    # Create API client for downloading files
    async with BenchmarkAPIClient(base_url=DEFAULT_BENCHMARK_API_URL) as api_client:
        # Create semaphore for concurrency control
        semaphore = asyncio.Semaphore(max_concurrent)

        # Run all tasks in parallel
        results = await asyncio.gather(
            *[
                run_task(
                    runner,
                    task,
                    output_dir,
                    semaphore,
                    api_client,
                    quiet,
                    task_counter,
                    total_tasks,
                )
                for task in tasks
            ],
            return_exceptions=False,
        )

        # Aggregate results
        successful = [r for r in results if r.get("success")]
        failed = [r for r in results if not r.get("success")]

        return {
            "total": len(results),
            "successful": len(successful),
            "failed": len(failed),
            "results": results,
            "successful_tasks": successful,
            "failed_tasks": failed,
        }


def print_summary(aggregated_results: dict[str, Any]) -> None:
    """Print a summary of the results.

    Args:
        aggregated_results: Dictionary with aggregated results
    """
    print("\n" + "=" * 60)
    print("BENCHMARK RUN SUMMARY")
    print("=" * 60)
    print(f"Total tasks:      {aggregated_results['total']}")
    print(f"Successful runs:  {aggregated_results['successful']} ✓")
    print(f"Failed runs:      {aggregated_results['failed']} ✗")
    print(
        f"Success rate:     {aggregated_results['successful'] / aggregated_results['total'] * 100:.1f}%"
    )
    print("=" * 60)

    # Print failed task details
    if aggregated_results["failed"] > 0:
        print("\nFailed Tasks:")
        print("-" * 60)
        for task in aggregated_results["failed_tasks"]:
            print(f"  • {task['task_id']}")
            print(f"    Query: {task.get('user_query', 'N/A')[:80]}...")
            print(f"    Error: {task.get('error', 'Unknown error')[:80]}")
            print()


def save_results(
    aggregated_results: dict[str, Any],
    output_dir: Path,
) -> None:
    """Save results to a JSON file.

    Args:
        aggregated_results: Dictionary with aggregated results
        output_dir: Directory to save the results
    """
    results_file = output_dir / "results.json"

    with open(results_file, "w") as f:
        json.dump(aggregated_results, f, indent=2)

    logger.info(f"Results saved to: {results_file}")


async def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Fetch and run benchmark tasks locally in parallel"
    )
    parser.add_argument(
        "--tags",
        nargs="+",
        required=True,
        help="Tags to filter tasks (OR logic for multiple tags)",
    )
    parser.add_argument(
        "--max-concurrent",
        type=int,
        default=DEFAULT_MAX_CONCURRENT,
        help=f"Maximum number of concurrent tasks (default: {DEFAULT_MAX_CONCURRENT})",
    )
    parser.add_argument(
        "--executor-url",
        help="SpreadJS executor URL (default: https://fairies-dev--spreadsheet-session-api-session-api.modal.run/)",
        default=DEFAULT_EXECUTOR_URL,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("./output"),
        help="Base output directory (default: ./output)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Timeout for each task in seconds (default: {DEFAULT_TIMEOUT_SECONDS})",
    )
    parser.add_argument(
        "--quiet",
        "-q",
        action="store_true",
        help="Quiet mode - show only progress, not detailed logs",
    )
    parser.add_argument(
        "--max-runs",
        type=int,
        help="Maximum number of tasks to run (useful for testing)",
    )

    args = parser.parse_args()

    # Set logging level based on quiet flag
    if args.quiet:
        logging.getLogger().setLevel(logging.WARNING)

    # Validate executor URL
    if not args.executor_url:
        logger.error(
            "--executor-url is required. Please provide the SpreadJS executor endpoint."
        )
        return

    # Create timestamped output directory
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_output_dir = args.output_dir / timestamp
    run_output_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Output directory: {run_output_dir}")

    try:
        # Fetch tasks
        tasks = await fetch_tasks(
            api_url=DEFAULT_BENCHMARK_API_URL,
            tags=args.tags,
        )

        if not tasks:
            logger.warning("No tasks found with the specified tags")
            return

        # Limit number of tasks if max_runs is specified
        if args.max_runs and args.max_runs < len(tasks):
            logger.info(f"Limiting tasks from {len(tasks)} to {args.max_runs}")
            tasks = tasks[: args.max_runs]

        # Run tasks in parallel
        aggregated_results = await run_tasks_parallel(
            tasks=tasks,
            executor_url=args.executor_url,
            output_dir=run_output_dir,
            max_concurrent=args.max_concurrent,
            timeout_seconds=args.timeout,
            quiet=args.quiet,
        )

        # Print summary
        print_summary(aggregated_results)

        # Save results to JSON
        save_results(aggregated_results, run_output_dir)

        logger.info("Done!")

    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(main())
