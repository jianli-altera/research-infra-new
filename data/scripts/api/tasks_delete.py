"""Script to clean up existing benchmark tasks by tags."""

import asyncio
import logging

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.benchmark_api.helpers import cleanup_existing_tasks
from data.src.core.config import BENCHMARK_API_URL

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main(tags: list[str]):
    """Clean up tasks with specified tags."""

    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL) as client:
        await cleanup_existing_tasks(client, tags)
        logger.info("Cleanup complete")


if __name__ == "__main__":
    """
    Usage:
    uv run -m data.scripts.api.tasks_delete
    """
    tags = ["pv_release_v21"]
    asyncio.run(main(tags))
