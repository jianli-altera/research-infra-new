"""
Basic verification example using VerificationClient.

This example demonstrates how to:
1. Get task definition from BenchmarkClient
2. Download the initial file using BenchmarkClient.download_file()
3. Verify the initial file against the task
"""

import asyncio
from getpass import getuser

from sheet_env_sdk.clients.benchmark import BenchmarkClient
from sheet_env_sdk.clients.verification import VerificationClient

# Configuration - modify these to use different services
BENCHMARK_BASE_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
VERIFICATION_BASE_URL = "https://shortcut-longdev--prod-verification-api-verification-api.modal.run"
BEARER_TOKEN = getuser()
TASK_ID = "Task_3"


async def main():
    benchmark = BenchmarkClient(base_url=BENCHMARK_BASE_URL, bearer_token=BEARER_TOKEN)
    verification = VerificationClient(base_url=VERIFICATION_BASE_URL, bearer_token=BEARER_TOKEN)

    # Get task definition to access initial file URL
    print(f"Fetching task definition for {TASK_ID}...")
    task_def = await benchmark.get_task_definition(TASK_ID)
    print(f"  Task query: {task_def.user_query}")

    # Download the initial file using the benchmark client
    init_path = None
    if task_def.initial_file:
        print("\nDownloading initial file...")
        init_path = benchmark.download_file(task_def.initial_file, "initial.xlsx")
        print(f"  Saved to: {init_path}")
    else:
        print("\nNo initial file available for this task")
        await benchmark.close()
        await verification.close()
        return

    # Verify the initial file
    print(f"\nVerifying {init_path} for task {TASK_ID}...")
    result = await verification.verify_with_file(task_id=TASK_ID, file_path=init_path)

    print("\nResults:")
    print(f"  Score: {result.score}")
    print(f"  Success: {result.success}")
    print(f"  Type: {result.verification_type}")

    if result.error:
        print(f"  Error: {result.error}")

    await benchmark.close()
    await verification.close()


if __name__ == "__main__":
    asyncio.run(main())
