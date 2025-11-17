"""Script to get all tasks without any labels."""

import asyncio
import logging

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main():
    """Get all tasks that have no tags."""
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL) as client:
        # Get all tasks without tag filtering
        result = await client.get_tasks(page_size=1000)
        all_tasks = result.get("tests", [])

        # Filter for tasks with no tags
        unlabeled_tasks = [
            task for task in all_tasks if not task.get("tags") or len(task.get("tags", [])) == 0
        ]

        logger.info(f"Total tasks: {len(all_tasks)}")
        logger.info(f"Unlabeled tasks: {len(unlabeled_tasks)}")

        # Print task IDs
        if unlabeled_tasks:
            logger.info("\nUnlabeled task IDs:")
            for task in unlabeled_tasks:
                task_id = task.get("task_id") or task.get("id")
                logger.info(f"  - {task_id}")

        return unlabeled_tasks


if __name__ == "__main__":
    """
    Usage:
    uv run -m scripts.get_unlabeled_tasks
    """
    asyncio.run(main())
