"""Download tasks from the benchmark API filtered by tags.

Usage:
    uv run -m scripts.api.tasks_download_by_tags programmatically_verifiable_tasks
    uv run -m scripts.api.tasks_download_by_tags --require-all-tags tag1 tag2
    uv run -m scripts.api.tasks_download_by_tags --output-dir custom/path tag1
"""

import argparse
import asyncio
import io
import sys
import zipfile
from pathlib import Path

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL
from data.src.core.utils.logger import setup_logger

logger = setup_logger(__name__)

DEFAULT_OUTPUT_BASE = Path("local_data")


async def fetch_tasks_by_tags(
    client: BenchmarkAPIClient,
    tags: list[str],
    require_all_tags: bool = False,
) -> list[dict]:
    """Fetch all tasks matching the specified tags.

    Args:
        client: API client
        tags: List of tags to filter by
        require_all_tags: If True, require ALL tags (AND). If False, require ANY tag (OR).

    Returns:
        List of task dicts
    """
    all_tasks = []
    page = 1
    page_size = 500

    while True:
        logger.info(f"Fetching page {page}...")
        result = await client.get_tasks(
            filter_tags=tags,
            page=page,
            page_size=page_size,
            require_all_tags=require_all_tags,
        )

        tasks = result.get("tests", [])
        if not tasks:
            break

        all_tasks.extend(tasks)
        logger.info(f"  Found {len(tasks)} matching tasks on page {page}")

        # Check if there are more pages
        if len(tasks) < page_size:
            break

        page += 1

    logger.info(f"Total tasks found: {len(all_tasks)}")
    return all_tasks


async def download_task(
    client: BenchmarkAPIClient,
    task_id: str,
    output_dir: Path,
) -> bool:
    """Download a single task as ZIP and extract to output directory.

    Args:
        client: API client
        task_id: Task ID to download
        output_dir: Directory to extract task files

    Returns:
        True if successful, False otherwise
    """
    try:
        zip_content = await client.export_task(task_id)

        # Extract ZIP directly to output_dir (ZIP already contains task_id folder)
        with zipfile.ZipFile(io.BytesIO(zip_content)) as zf:
            zf.extractall(output_dir)

        logger.debug(f"✓ Downloaded {task_id}")
        return True

    except Exception as e:
        logger.error(f"✗ Failed to download {task_id}: {e}")
        return False


async def main(
    tags: list[str],
    require_all_tags: bool = False,
    output_dir: Path | None = None,
):
    """Download tasks matching specified tags.

    Args:
        tags: List of tags to filter by
        require_all_tags: If True, require ALL tags. If False, require ANY tag.
        output_dir: Optional output directory (defaults to local_data/{tags})
    """
    if not tags:
        logger.error("At least one tag is required")
        sys.exit(1)

    # Determine output directory
    if output_dir is None:
        folder_name = "__".join(sorted(tags))
        output_dir = DEFAULT_OUTPUT_BASE / folder_name

    output_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Downloading tasks with tags: {', '.join(tags)}")
    logger.info(f"Tag matching mode: {'ALL tags (AND)' if require_all_tags else 'ANY tag (OR)'}")
    logger.info(f"Output directory: {output_dir}\n")

    async with BenchmarkAPIClient(
        base_url=BENCHMARK_API_URL,
        max_concurrent=10,
        timeout=300,
    ) as client:
        # Fetch all matching tasks
        tasks = await fetch_tasks_by_tags(client, tags, require_all_tags)

        if not tasks:
            logger.warning("No tasks found matching the specified tags")
            return

        # Extract task IDs
        task_ids = [task["task_id"] for task in tasks]

        # Download all tasks with concurrency limit
        logger.info(f"Downloading {len(task_ids)} tasks...\n")

        semaphore = asyncio.Semaphore(10)

        async def download_with_semaphore(task_id: str):
            async with semaphore:
                return await download_task(client, task_id, output_dir)

        results = await asyncio.gather(*[download_with_semaphore(tid) for tid in task_ids])

        # Summary
        success_count = sum(results)
        logger.info("=" * 60)
        logger.info("Download complete!")
        logger.info(f"  Success: {success_count}/{len(task_ids)}")
        logger.info(f"  Output: {output_dir.absolute()}")
        logger.info("=" * 60)


if __name__ == "__main__":
    """
    Example usage:
        uv run -m data.scripts.api.tasks_download_by_tags pv_release_v21
    """
    parser = argparse.ArgumentParser(description="Download tasks from benchmark API by tags")
    parser.add_argument(
        "tags",
        nargs="+",
        help="One or more tags to filter by",
    )
    parser.add_argument(
        "--require-all-tags",
        action="store_true",
        help="Require ALL specified tags (AND logic). Default is ANY tag (OR logic).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Output directory (default: local_data/{tags})",
    )

    args = parser.parse_args()

    asyncio.run(main(args.tags, args.require_all_tags, args.output_dir))
