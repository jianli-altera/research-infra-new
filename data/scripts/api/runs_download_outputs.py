"""Download batch outputs for a specific benchmark run."""

import asyncio
from pathlib import Path

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL, get_benchmark_api_key
from data.src.core.download import download_batch_outputs
from data.src.core.utils.logger import setup_logger

logger = setup_logger("download_run_outputs")


async def download_run_outputs(run_id: str, output_dir: str) -> None:
    """Download all batch outputs for a benchmark run.

    Args:
        run_id: Benchmark run ID (e.g., 'benchmark_20251030_020058_6e2abf5d')
        output_dir: Directory to save outputs (will be created if doesn't exist)
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    logger.info(f"Downloading outputs for run: {run_id}")
    logger.info(f"Output directory: {output_path}")
    async with BenchmarkAPIClient(
        base_url=BENCHMARK_API_URL, auth_token=get_benchmark_api_key()
    ) as client:
        await download_batch_outputs(run_id=run_id, output_path=str(output_path), api_client=client)

    logger.info(f"Download complete. Outputs saved to: {output_path}")


if __name__ == "__main__":
    """
    Example usage:
        uv run -m data.scripts.api.runs_download_outputs
    """
    # Configuration
    RUN_ID = "benchmark_20251125_221217_da2524ea"
    OUTPUT_DIR = "local_data/ssb_verified_1125"

    asyncio.run(download_run_outputs(RUN_ID, OUTPUT_DIR))
