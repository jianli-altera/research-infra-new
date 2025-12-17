"""
Fetch benchmark scores for api-user from pv_release_v21 tasks.

This script:
1. Lists all benchmark runs by api-user in a date range
2. Fetches detailed per-task scores for each run
3. Saves data to parquet files for efficient analysis

Usage:
    python -m data.scripts.fetch_benchmark_scores

Output:
    - data/benchmark_data/benchmark_runs.parquet - run-level data
    - data/benchmark_data/task_scores.parquet - per-task scores
"""

import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

# Configuration
API_BASE_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"


def get_api_key() -> str:
    """Get API key from environment variable.

    Returns:
        API key string

    Raises:
        ValueError: If BENCHMARK_API_KEY environment variable is not set
    """
    import os

    api_key = os.getenv("BENCHMARK_API_KEY")
    if not api_key:
        raise ValueError(
            "BENCHMARK_API_KEY environment variable is required. "
            "Set it in your shell: export BENCHMARK_API_KEY=<your-key>"
        )
    return api_key


# =============================================================================
# CONFIGURATION - Modify these for different analyses
# =============================================================================

# Date range (UTC)
START_DATE = datetime(2025, 12, 9, 0, 0, 0, tzinfo=timezone.utc)
END_DATE = datetime(2025, 12, 16, 23, 59, 59, tzinfo=timezone.utc)

# Target user and task set
TARGET_USER = "api-user"
TARGET_TAG = "pv_release_v21"

# Output directory - automatically named by date range
BASE_OUTPUT_DIR = Path(__file__).parent.parent / "benchmark_data"
OUTPUT_DIR = (
    BASE_OUTPUT_DIR / f"{START_DATE.strftime('%Y-%m-%d')}_to_{END_DATE.strftime('%Y-%m-%d')}"
)

# Concurrency control
MAX_CONCURRENT_REQUESTS = 5
REQUEST_DELAY_SECONDS = 0.2  # Delay between batches

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class BenchmarkScoreFetcher:
    """Fetches benchmark scores from the API with rate limiting."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        max_concurrent: int = 5,
        timeout: int = 120,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.max_concurrent = max_concurrent
        self.timeout = timeout
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self):
        headers = {"Authorization": f"ApiKey {self.api_key}"}
        self._client = httpx.AsyncClient(
            timeout=self.timeout,
            headers=headers,
            follow_redirects=True,
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._client:
            await self._client.aclose()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
    )
    async def _request(
        self,
        method: str,
        endpoint: str,
        params: dict | None = None,
    ) -> dict:
        """Make an API request with retry logic."""
        if not self._client:
            raise RuntimeError("Client not initialized")

        url = f"{self.base_url}{endpoint}"

        async with self._semaphore:
            response = await self._client.request(
                method=method,
                url=url,
                params=params,
            )

            if response.status_code >= 400:
                logger.error(f"API error {response.status_code}: {response.text[:500]}")
                response.raise_for_status()

            return response.json()

    async def list_benchmark_runs(
        self,
        created_by: str,
        page: int = 1,
        page_size: int = 100,
    ) -> dict:
        """List benchmark runs with pagination."""
        return await self._request(
            method="GET",
            endpoint="/v1/benchmark-runs",
            params={
                "created_by": created_by,
                "page": page,
                "page_size": page_size,
            },
        )

    async def get_run_details(self, run_id: str) -> dict:
        """Get detailed benchmark run info including task scores."""
        return await self._request(
            method="GET",
            endpoint=f"/v1/benchmark-runs/{run_id}",
        )

    async def fetch_all_runs_by_user(
        self,
        user: str,
        start_date: datetime,
        end_date: datetime,
    ) -> list[dict]:
        """Fetch all runs by a user within a date range."""
        all_runs = []
        page = 1
        page_size = 100

        logger.info(f"Fetching runs for user '{user}' from {start_date} to {end_date}")

        while True:
            logger.info(f"Fetching page {page}...")
            result = await self.list_benchmark_runs(
                created_by=user,
                page=page,
                page_size=page_size,
            )

            runs = result.get("runs", [])
            if not runs:
                break

            # Filter by date range
            for run in runs:
                created_at_str = run.get("created_at")
                if not created_at_str:
                    continue

                # Parse ISO format timestamp
                try:
                    # Handle various ISO formats
                    created_at_str = created_at_str.replace("Z", "+00:00")
                    if "+" not in created_at_str and "-" not in created_at_str[10:]:
                        created_at_str += "+00:00"
                    created_at = datetime.fromisoformat(created_at_str)

                    # Make timezone-aware if naive
                    if created_at.tzinfo is None:
                        created_at = created_at.replace(tzinfo=timezone.utc)
                except ValueError as e:
                    logger.warning(f"Could not parse date '{created_at_str}': {e}")
                    continue

                if start_date <= created_at <= end_date:
                    all_runs.append(run)
                elif created_at < start_date:
                    # Runs are sorted by created_at desc, so we can stop early
                    # Actually, let's not assume ordering and continue
                    pass

            # Check if there are more pages
            if not result.get("has_more", False):
                break

            page += 1
            await asyncio.sleep(REQUEST_DELAY_SECONDS)

        logger.info(f"Found {len(all_runs)} runs in date range")
        return all_runs

    async def fetch_run_details_batch(
        self,
        run_ids: list[str],
        batch_size: int = 10,
    ) -> list[dict]:
        """Fetch details for multiple runs with batching."""
        all_details = []
        total = len(run_ids)

        for i in range(0, total, batch_size):
            batch = run_ids[i : i + batch_size]
            logger.info(
                f"Fetching details batch {i // batch_size + 1}/{(total + batch_size - 1) // batch_size} ({len(batch)} runs)"
            )

            tasks = [self.get_run_details(run_id) for run_id in batch]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for run_id, result in zip(batch, results):
                if isinstance(result, Exception):
                    logger.error(f"Failed to fetch details for {run_id}: {result}")
                else:
                    all_details.append(result)

            # Small delay between batches
            if i + batch_size < total:
                await asyncio.sleep(REQUEST_DELAY_SECONDS)

        logger.info(f"Successfully fetched details for {len(all_details)}/{total} runs")
        return all_details


def parse_run_data(run_details: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Parse run details into DataFrames.

    Returns:
        - runs_df: Run-level data
        - task_scores_df: Per-task scores with run metadata
    """
    runs_data = []
    task_scores_data = []

    for run in run_details:
        run_id = run.get("benchmark_run_id", "")
        created_at = run.get("created_at", "")
        status = run.get("status", "")
        agent_commit_id = run.get("agent_commit_id", "")
        created_by = run.get("created_by", "")
        agent_server_url = run.get("agent_server_url", "")
        avg_score = run.get("avg_programmatic_score")
        total_executions = run.get("total_executions", 0)

        # Run-level score stats
        score_stats = run.get("score_stats_by_type", {}) or {}

        runs_data.append(
            {
                "benchmark_run_id": run_id,
                "created_at": created_at,
                "status": status,
                "agent_commit_id": agent_commit_id,
                "created_by": created_by,
                "agent_server_url": agent_server_url,
                "avg_programmatic_score": avg_score,
                "total_executions": total_executions,
                "score_stats_by_type": score_stats,
            }
        )

        # Per-task scores
        task_score_details = run.get("task_score_details", {}) or {}
        for task_id, task_detail in task_score_details.items():
            if isinstance(task_detail, dict):
                task_avg = task_detail.get("avg_programmatic_score")
                task_stats = task_detail.get("score_stats_by_type", {}) or {}

                # Extract individual verifier scores
                accuracy_stats = task_stats.get("accuracy_verification", {})
                spreadsheet_stats = task_stats.get("spreadsheet_benchmark_verification", {})

                task_scores_data.append(
                    {
                        "benchmark_run_id": run_id,
                        "created_at": created_at,
                        "agent_commit_id": agent_commit_id,
                        "task_id": task_id,
                        "avg_programmatic_score": task_avg,
                        # Accuracy verification
                        "accuracy_avg": accuracy_stats.get("avg"),
                        "accuracy_min": accuracy_stats.get("min"),
                        "accuracy_max": accuracy_stats.get("max"),
                        "accuracy_count": accuracy_stats.get("count"),
                        # Spreadsheet benchmark verification
                        "spreadsheet_avg": spreadsheet_stats.get("avg"),
                        "spreadsheet_min": spreadsheet_stats.get("min"),
                        "spreadsheet_max": spreadsheet_stats.get("max"),
                        "spreadsheet_count": spreadsheet_stats.get("count"),
                    }
                )

    runs_df = pd.DataFrame(runs_data)
    task_scores_df = pd.DataFrame(task_scores_data)

    # Convert timestamps
    if not runs_df.empty and "created_at" in runs_df.columns:
        runs_df["created_at"] = pd.to_datetime(runs_df["created_at"], utc=True)
    if not task_scores_df.empty and "created_at" in task_scores_df.columns:
        task_scores_df["created_at"] = pd.to_datetime(task_scores_df["created_at"], utc=True)

    return runs_df, task_scores_df


async def main():
    """Main entry point."""
    logger.info("=" * 60)
    logger.info("Benchmark Score Fetcher")
    logger.info("=" * 60)
    logger.info(f"Target user: {TARGET_USER}")
    logger.info(f"Date range: {START_DATE.date()} to {END_DATE.date()}")
    logger.info(f"Output directory: {OUTPUT_DIR}")

    # Create output directory
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Get API key from environment
    api_key = get_api_key()

    async with BenchmarkScoreFetcher(
        base_url=API_BASE_URL,
        api_key=api_key,
        max_concurrent=MAX_CONCURRENT_REQUESTS,
    ) as fetcher:
        # Step 1: Fetch all runs in date range
        logger.info("\n--- Step 1: Fetching run list ---")
        runs = await fetcher.fetch_all_runs_by_user(
            user=TARGET_USER,
            start_date=START_DATE,
            end_date=END_DATE,
        )

        if not runs:
            logger.warning("No runs found in date range!")
            return

        # Step 2: Fetch detailed info for each run
        logger.info("\n--- Step 2: Fetching run details ---")
        run_ids = [r["benchmark_run_id"] for r in runs]
        logger.info(f"Fetching details for {len(run_ids)} runs...")

        run_details = await fetcher.fetch_run_details_batch(
            run_ids=run_ids,
            batch_size=10,
        )

    # Step 3: Parse and save data
    logger.info("\n--- Step 3: Parsing and saving data ---")
    runs_df, task_scores_df = parse_run_data(run_details)

    logger.info(f"Runs DataFrame: {len(runs_df)} rows")
    logger.info(f"Task Scores DataFrame: {len(task_scores_df)} rows")

    # Save to parquet
    runs_path = OUTPUT_DIR / "benchmark_runs.parquet"
    task_scores_path = OUTPUT_DIR / "task_scores.parquet"

    runs_df.to_parquet(runs_path, index=False)
    task_scores_df.to_parquet(task_scores_path, index=False)

    logger.info(f"\nSaved to:")
    logger.info(f"  - {runs_path}")
    logger.info(f"  - {task_scores_path}")

    # Print summary
    logger.info("\n--- Summary ---")
    logger.info(f"Total runs: {len(runs_df)}")
    logger.info(f"Total task scores: {len(task_scores_df)}")

    if not task_scores_df.empty:
        unique_tasks = task_scores_df["task_id"].nunique()
        logger.info(f"Unique tasks: {unique_tasks}")

        if "avg_programmatic_score" in task_scores_df.columns:
            avg_score = task_scores_df["avg_programmatic_score"].mean()
            logger.info(f"Overall avg score: {avg_score:.2f}")

    if not runs_df.empty:
        unique_commits = runs_df["agent_commit_id"].nunique()
        logger.info(f"Unique agent commits: {unique_commits}")


if __name__ == "__main__":
    asyncio.run(main())
