#!/usr/bin/env python3
"""Download and verify a benchmark run against pv_release_v21 tasks.

This script:
1. Downloads benchmark run outputs
2. Downloads pv_release_v21 tasks (if not already present)
3. Runs all verifiers on the outputs

Usage:
    uv run -m data.scripts.release.verify_benchmark <benchmark_id>
"""

import argparse
import asyncio
import sys
from pathlib import Path

from data.scripts.release.utils import (
    download_and_extract_durations,
    download_run_outputs,
    download_tasks_by_tags,
    verify_outputs,
)
from data.src.core.utils.logger import setup_logger

logger = setup_logger(__name__)

DEFAULT_TASKS_TAG = "pv_release_v21"
LOCAL_DATA_DIR = Path("local_data")


async def main(benchmark_id: str):
    """Download benchmark outputs and verify against pv_release_v21 tasks.

    Args:
        benchmark_id: Benchmark run ID (e.g., 'benchmark_20251116_053255_4cb2fc4b')
    """
    # Setup paths
    output_dir = LOCAL_DATA_DIR / benchmark_id
    tasks_dir = LOCAL_DATA_DIR / DEFAULT_TASKS_TAG

    logger.info(f"Benchmark ID: {benchmark_id}")
    logger.info(f"Output directory: {output_dir}")
    logger.info(f"Tasks directory: {tasks_dir}\n")

    # Step 1: Download benchmark outputs
    logger.info("=" * 60)
    logger.info("Step 1: Downloading benchmark outputs...")
    logger.info("=" * 60)
    await download_run_outputs(benchmark_id, str(output_dir))
    logger.info("")

    # Step 2: Download tasks if not already present
    logger.info("=" * 60)
    logger.info("Step 2: Checking for pv_release_v21 tasks...")
    logger.info("=" * 60)
    if tasks_dir.exists() and any(tasks_dir.iterdir()):
        logger.info(f"Tasks already downloaded at {tasks_dir}")
        logger.info(f"Found {len(list(tasks_dir.iterdir()))} items")
    else:
        logger.info(f"Downloading tasks with tag: {DEFAULT_TASKS_TAG}")
        await download_tasks_by_tags(
            tags=[DEFAULT_TASKS_TAG],
            output_dir=tasks_dir,
            require_all_tags=False,
        )
    logger.info("")

    # Step 3: Run verifiers
    logger.info("=" * 60)
    logger.info("Step 3: Running verifiers...")
    logger.info("=" * 60)
    verify_outputs(output_dir, tasks_dir, color_output=False)
    logger.info("")

    # Step 4: Download run details and extract durations
    logger.info("=" * 60)
    logger.info("Step 4: Downloading run details and extracting durations...")
    logger.info("=" * 60)
    await download_and_extract_durations(benchmark_id, output_dir)
    logger.info("")

    # Done
    logger.info("=" * 60)
    logger.info("Verification complete!")
    logger.info("Results saved to:")
    logger.info(f"  - {output_dir / '_verification.json'}")
    logger.info(f"  - {output_dir / '_task_durations.csv'}")
    logger.info("=" * 60)


if __name__ == "__main__":
    """
    Example usage:
        uv run -m data.scripts.release.verify_benchmark benchmark_20251117_054235_dc41f539
    """
    parser = argparse.ArgumentParser(
        description="Download and verify a benchmark run against pv_release_v21 tasks"
    )
    parser.add_argument(
        "benchmark_id",
        help="Benchmark run ID (e.g., 'benchmark_20251116_053255_4cb2fc4b')",
    )

    args = parser.parse_args()

    try:
        asyncio.run(main(args.benchmark_id))
    except KeyboardInterrupt:
        logger.info("\nInterrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Error: {e}")
        sys.exit(1)
