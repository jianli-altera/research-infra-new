"""Script to delete all tasks without any labels."""

import asyncio
import logging

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main():
    """Delete all tasks that have no tags."""
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL) as client:
        # Get all tasks without tag filtering
        result = await client.get_tasks(page_size=1000)
        all_tasks = result.get("tests", [])

        # Filter for tasks with no tags
        unlabeled_tasks = [
            task for task in all_tasks if not task.get("tags") or len(task.get("tags", [])) == 0
        ]

        logger.info(f"Total tasks: {len(all_tasks)}")
        logger.info(f"Unlabeled tasks found: {len(unlabeled_tasks)}")

        if unlabeled_tasks:
            task_ids = [task.get("task_id") or task.get("id") for task in unlabeled_tasks]
            logger.info(f"\nDeleting {len(task_ids)} unlabeled tasks...")

            result = await client.delete_tasks_batch(task_ids)
            logger.info(f"Deleted: {result['deleted']}")
            logger.info(f"Failed: {result['failed']}")

            if result["failed_ids"]:
                logger.warning(f"Failed to delete: {result['failed_ids']}")
        else:
            logger.info("No unlabeled tasks to delete")


if __name__ == "__main__":
    """
    Usage:
    uv run -m scripts.delete_unlabeled_tasks
    """
    asyncio.run(main())
