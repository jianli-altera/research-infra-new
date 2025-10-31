"""
Basic benchmark client usage example.

This example demonstrates how to fetch task definitions and access task files.
"""

import asyncio
from getpass import getuser

from sheet_env_sdk.clients.benchmark import BenchmarkClient

# Configuration - modify these to use different services
BENCHMARK_BASE_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
BEARER_TOKEN = getuser()
TASK_ID = "Task_3"


async def main():
    benchmark = BenchmarkClient(base_url=BENCHMARK_BASE_URL, bearer_token=BEARER_TOKEN)

    # Get task definition
    task = await benchmark.get_task_definition(TASK_ID)

    print(f"Task ID: {TASK_ID}")
    print(f"User Query: {task.user_query}")
    print(f"Initial File: {task.initial_file}")
    print(f"File Uploads: {task.file_uploads}")

    # Get file URL
    file_url = benchmark.get_file_url(task.initial_file)
    print(f"\nInitial File URL: {file_url}")

    # Get URLs for all uploaded files
    if task.file_uploads:
        print("\nUploaded File URLs:")
        for file_path in task.file_uploads:
            url = benchmark.get_file_url(file_path)
            print(f"  {file_path} -> {url}")

    await benchmark.close()


if __name__ == "__main__":
    asyncio.run(main())
