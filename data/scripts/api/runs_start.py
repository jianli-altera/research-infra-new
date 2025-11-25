#!/usr/bin/env python3
"""
Start a benchmark run with specified tags, model, target URL, and repeat count.

Configure parameters at the top of main(), then run:
    uv run -m scripts.api.runs_start
"""

import asyncio
import os
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.benchmark_api.helpers import start_benchmark_run
from data.src.core.config import (
    BENCHMARK_API_URL,
    DEFAULT_MODEL,
    SIMPLE_ACTION_AGENT_MODE,
    TARGET_URL,
)
from data.src.core.utils.logger import setup_logger

logger = setup_logger("start_run")


async def main(
    target_url: str,
    repeat_count: int,
    tags: list[str],
    max_concurrent_sessions: int | None = None,
):
    # ========== CONFIGURATION ==========
    AUTH = os.getenv("BENCHMARK_AUTH_USER", "peter")
    # ===================================

    logger.info("=" * 80)
    logger.info("STARTING BENCHMARK RUN")
    logger.info("=" * 80)
    logger.info(f"Tags: {', '.join(tags)}")
    logger.info(f"Target URL: {target_url}")
    logger.info(f"Repeat count: {repeat_count}")
    logger.info(f"Max concurrent sessions: {max_concurrent_sessions or 'unlimited'}")
    logger.info(f"Auth user: {AUTH}")
    logger.info("=" * 80)

    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token=AUTH) as client:
        # Start benchmark run
        run_id = await start_benchmark_run(
            client=client,
            tags=tags,
            model=DEFAULT_MODEL,
            agent_mode=SIMPLE_ACTION_AGENT_MODE,
            target_url=target_url,
            repeat_count=repeat_count,
            max_concurrent_sessions=max_concurrent_sessions,
        )

        logger.info("=" * 80)
        logger.info(f"✓ Benchmark run started: {run_id}")
        logger.info("=" * 80)
        logger.info(f"\nRun ID: {run_id}")
        logger.info("\nTo monitor progress, use:")
        logger.info(f"  uv run -m scripts.api.runs_download_outputs --run-id {run_id}")


if __name__ == "__main__":
    """
    Main entry point.

    Example:
    uv run -m scripts.api.runs_start
    """
    TARGET_URL = "https://dev.tryshortcut.ai/?apiUrl=https://712.preview.fundamentalresearch.ai&useInterrupt=false"
    REPEAT_COUNT = 4
    TAGS = ["ssb_verified"]
    MAX_CONCURRENT_SESSIONS = (
        None  # Set to integer to limit concurrency (e.g., 5), or None for unlimited
    )

    asyncio.run(
        main(
            target_url=TARGET_URL,
            repeat_count=REPEAT_COUNT,
            tags=TAGS,
            max_concurrent_sessions=MAX_CONCURRENT_SESSIONS,
        )
    )
