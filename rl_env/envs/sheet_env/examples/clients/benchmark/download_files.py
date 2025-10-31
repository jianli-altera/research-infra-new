"""
Download task files example using BenchmarkClient.

This example demonstrates how to download task files to local disk.
"""

import asyncio
from getpass import getuser

import httpx

from sheet_env_sdk.clients.benchmark import BenchmarkClient

# Configuration - modify these to use different services
BENCHMARK_BASE_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
BEARER_TOKEN = getuser()
TASK_ID = "Task_3"
OUTPUT_DIR = "."  # Directory to save downloaded files


async def main():
    benchmark = BenchmarkClient(base_url=BENCHMARK_BASE_URL, bearer_token=BEARER_TOKEN)

    task = await benchmark.get_task_definition(TASK_ID)
    print(f"Downloading files for task: {TASK_ID}")

    # Download initial file
    init_url = benchmark.get_file_url(task.initial_file)
    async with httpx.AsyncClient() as client:
        print("\nDownloading initial file...")
        response = await client.get(init_url)
        response.raise_for_status()

        filename = f"{OUTPUT_DIR}/initial.xlsx"
        with open(filename, "wb") as f:
            f.write(response.content)
        print(f"  Saved to {filename}: {len(response.content)} bytes")

        # Download additional files
        if task.file_uploads:
            print(f"\nDownloading {len(task.file_uploads)} additional files...")
            for file_path in task.file_uploads:
                file_url = benchmark.get_file_url(file_path)
                response = await client.get(file_url)
                response.raise_for_status()

                filename = f"{OUTPUT_DIR}/{file_path.split('/')[-1]}"
                with open(filename, "wb") as f:
                    f.write(response.content)
                print(f"  Saved to {filename}: {len(response.content)} bytes")

    await benchmark.close()


if __name__ == "__main__":
    asyncio.run(main())
