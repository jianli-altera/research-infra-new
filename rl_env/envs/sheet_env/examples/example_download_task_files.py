#!/usr/bin/env python3
"""
Example: Download initial files for a task without creating a session.

This example demonstrates how to:
1. Get task information from the benchmark service
2. Download the initial file for a task
3. Optionally download additional file uploads
"""

import asyncio
import logging
from pathlib import Path

import httpx

from rl_env.envs.sheet_env.sheet_env_client import (
    ALLOWED_BEARER_TOKEN,
    DEFAULT_BENCHMARK_URL,
    BenchmarkClient,
    get_task_info,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger(__name__)


async def download_file(url: str, output_path: Path, bearer_token: str = None):
    """
    Download a file from a URL.

    Args:
        url: URL to download from
        output_path: Path to save the file
        bearer_token: Optional bearer token for authentication
    """
    headers = {}
    if bearer_token:
        headers["Authorization"] = f"Bearer {bearer_token}"

    async with httpx.AsyncClient(timeout=60.0) as client:
        logger.info(f"Downloading from: {url}")
        response = await client.get(url, headers=headers)
        response.raise_for_status()

        # Create parent directories if they don't exist
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Write file
        output_path.write_bytes(response.content)
        logger.info(f"✅ Saved to: {output_path} ({len(response.content)} bytes)")


async def download_task_files_simple(task_id: str):
    """
    Simple example using the get_task_info helper function.

    Args:
        task_id: Task identifier
    """
    logger.info(f"=== Downloading files for task: {task_id} (Simple method) ===")

    # Get task information using helper function
    task_info = await get_task_info(task_id)

    print(f"\nTask Query: {task_info['user_query']}")
    print(f"Initial File: {task_info['initial_file']}")
    print(f"File Uploads: {task_info['file_uploads']}")

    # Download initial file
    output_dir = Path("downloads") / task_id
    initial_file_path = output_dir / "initial_file.xlsx"

    # Construct URL (manually for this example)
    file_url = f"{DEFAULT_BENCHMARK_URL}/files/{task_info['initial_file']}"
    await download_file(file_url, initial_file_path, ALLOWED_BEARER_TOKEN)

    print(f"\n✅ Downloaded initial file to: {initial_file_path}")


async def download_task_files_detailed(task_id: str):
    """
    Detailed example using BenchmarkClient directly with get_file_url method.

    Args:
        task_id: Task identifier
    """
    logger.info(f"=== Downloading files for task: {task_id} (Detailed method) ===")

    # Create benchmark client
    async with BenchmarkClient(
        base_url=DEFAULT_BENCHMARK_URL,
        bearer_token=ALLOWED_BEARER_TOKEN,
        timeout=60.0,
    ) as client:
        # Get task definition
        task_def = await client.get_task_definition(task_id)

        print(f"\nTask Query: {task_def['user_query']}")
        print(f"Initial File: {task_def['initial_file']}")
        print(f"File Uploads: {task_def['file_uploads']}")

        # Create output directory
        output_dir = Path("downloads") / task_id
        output_dir.mkdir(parents=True, exist_ok=True)

        # Download initial file using get_file_url method
        if task_def["initial_file"]:
            initial_file_url = client.get_file_url(task_def["initial_file"])
            initial_file_path = output_dir / "initial_file.xlsx"
            await download_file(
                initial_file_url, initial_file_path, ALLOWED_BEARER_TOKEN
            )
            print(f"✅ Downloaded initial file to: {initial_file_path}")

        # Download additional file uploads if any
        if task_def["file_uploads"]:
            print(f"\nDownloading {len(task_def['file_uploads'])} additional files...")
            for i, file_path in enumerate(task_def["file_uploads"], 1):
                file_url = client.get_file_url(file_path)
                # Extract filename from path
                filename = Path(file_path).name
                output_path = output_dir / filename
                await download_file(file_url, output_path, ALLOWED_BEARER_TOKEN)
                print(
                    f"✅ Downloaded file {i}/{len(task_def['file_uploads'])}: {output_path}"
                )

        print(f"\n✅ All files downloaded to: {output_dir}")


async def main():
    """Run examples"""
    # Example task IDs - replace with your actual task IDs
    task_id = "Task_3"

    # Method 1: Simple approach with helper function
    print("\n" + "=" * 70)
    print("METHOD 1: Simple approach using get_task_info helper")
    print("=" * 70)
    await download_task_files_simple(task_id)

    # Method 2: Detailed approach with BenchmarkClient
    print("\n" + "=" * 70)
    print("METHOD 2: Detailed approach using BenchmarkClient")
    print("=" * 70)
    await download_task_files_detailed(task_id)

    print("\n✅ All examples completed!")


if __name__ == "__main__":
    asyncio.run(main())
