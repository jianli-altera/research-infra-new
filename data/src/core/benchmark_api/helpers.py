"""Helper functions for benchmark API operations."""

import logging

from data.src.core.config import TARGET_URL

from .client import BenchmarkAPIClient

logger = logging.getLogger(__name__)


async def cleanup_existing_tasks(client: BenchmarkAPIClient, tags: list[str]) -> None:
    """Delete existing tasks with specified tags.

    Args:
        client: BenchmarkAPIClient instance
        tags: List of tags to filter tasks for deletion
    """
    logger.info(f"Pre-cleanup: Deleting existing tasks with tags {tags}")
    result = await client.get_tasks(filter_tags=tags)
    existing_tasks = result.get("tests", [])
    if existing_tasks:
        logger.info(f"Found {len(existing_tasks)} existing tasks to cleanup")
        await client.delete_tasks_batch(
            task_ids=[t.get("task_id") or t.get("id") for t in existing_tasks]
        )
        logger.info(f"Deleted {len(existing_tasks)} existing tasks")
    else:
        logger.info("No existing tasks found")


async def start_benchmark_run(
    client: BenchmarkAPIClient,
    model: str,
    agent_mode: str,
    task_ids_dict: dict[str, int] | None = None,
    tags: list[str] | None = None,
    programmatic_only: bool = True,
    large: bool = True,
    target_url: str = TARGET_URL,
    repeat_count: int = 1,
    max_concurrent_sessions: int | None = None,
) -> str:
    """Start a benchmark run and return the run_id.

    Args:
        client: BenchmarkAPIClient instance
        task_ids_dict: Dict mapping task IDs to repeat counts
        model: Model identifier
        agent_mode: Agent execution mode
        programmatic_only: Whether to run only programmatic verification
        large: Use large-scale configuration
        target_url: Target URL for benchmark execution
        repeat_count: Number of runs per task
        max_concurrent_sessions: Maximum number of concurrent sessions (None = unlimited)

    Returns:
        str: run_id for the started benchmark
    """
    result = await client.start_benchmark(
        task_ids=task_ids_dict,
        tags=tags,
        model=model,
        agent_mode=agent_mode,
        programmatic_only=programmatic_only,
        large=large,
        target_url=target_url,
        repeat_count=repeat_count,
        max_concurrent_sessions=max_concurrent_sessions,
    )
    return result["run_id"]
