"""
Fetch multiple tasks concurrently using BenchmarkClient.

This example demonstrates how to fetch multiple task definitions in parallel.
"""

import asyncio
from getpass import getuser

from sheet_env_sdk.clients.benchmark import BenchmarkClient

# Configuration - modify these to use different services
BENCHMARK_BASE_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
BEARER_TOKEN = getuser()
TASK_ID_START = 1
TASK_ID_END = 10


async def fetch_task(benchmark: BenchmarkClient, task_id: str):
    """Fetch a single task and handle errors."""
    try:
        task = await benchmark.get_task_definition(task_id)
        return (task_id, task, None)
    except Exception as e:
        return (task_id, None, str(e))


async def main():
    benchmark = BenchmarkClient(base_url=BENCHMARK_BASE_URL, bearer_token=BEARER_TOKEN)

    # Fetch multiple tasks in parallel
    task_ids = [f"Task_{i}" for i in range(TASK_ID_START, TASK_ID_END + 1)]

    print(f"Fetching {len(task_ids)} tasks in parallel...")
    results = await asyncio.gather(*[fetch_task(benchmark, task_id) for task_id in task_ids])

    # Separate successful and failed
    successful = [(tid, task) for tid, task, err in results if task]
    failed = [(tid, err) for tid, _, err in results if err]

    print(f"\nResults: {len(successful)} successful, {len(failed)} failed")

    if successful:
        print("\nSuccessful tasks:")
        for task_id, task in successful:
            query_preview = (
                task.user_query[:60] + "..." if len(task.user_query) > 60 else task.user_query
            )
            print(f"  {task_id}: {query_preview}")

    if failed:
        print("\nFailed tasks:")
        for task_id, error in failed:
            print(f"  {task_id}: {error}")

    await benchmark.close()


if __name__ == "__main__":
    asyncio.run(main())
