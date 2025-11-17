"""Script to count tasks with a specific tag."""

import asyncio
import logging

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main(tag: str):
    """Count tasks with specified tag."""
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL) as client:
        all_tasks = []
        page = 1
        page_size = 1000

        while True:
            result = await client.get_tasks(
                filter_tags=[tag], page=page, page_size=page_size
            )
            tasks = result.get("tests", [])
            all_tasks.extend(tasks)

            logger.info(f"Page {page}: {len(tasks)} tasks")

            # Check if we got fewer tasks than page_size (last page)
            if len(tasks) < page_size:
                break

            page += 1

        logger.info(f"\nTotal tasks with tag '{tag}': {len(all_tasks)}")
        return len(all_tasks)


if __name__ == "__main__":
    """
    Usage:
    uv run -m scripts.count_tasks_by_tag
    """
    tag = "jordi_bench_0425"
    asyncio.run(main(tag))
