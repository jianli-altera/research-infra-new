"""
Batch verification example using VerificationClient and BenchmarkClient.

This example demonstrates how to:
1. Download initial files for multiple tasks using BenchmarkClient
2. Verify the initial files against task definitions concurrently
"""
import asyncio
from getpass import getuser

from sheet_env_sdk.clients.benchmark import BenchmarkClient
from sheet_env_sdk.clients.verification import VerificationClient
from sheet_env_sdk.models import VerificationResponse

# Configuration - modify these to use different services
BENCHMARK_BASE_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
VERIFICATION_BASE_URL = "https://shortcut-longdev--prod-verification-api-verification-api.modal.run"
BEARER_TOKEN = getuser()

# List of task IDs to verify
TASK_IDS = ["Task_1", "Task_2", "Task_3"]


async def download_and_verify_task(benchmark, verification, task_id):
    """Download initial file and verify it for a task."""
    try:
        # Get task definition
        task_def = await benchmark.get_task_definition(task_id)

        # Download initial file if available
        if not task_def.initial_file:
            return (task_id, VerificationResponse(
                score=0.0,
                verification_type="error",
                success=False,
                error="No initial file available"
            ))

        init_path = benchmark.download_file(
            task_def.initial_file,
            f"{task_id}_initial.xlsx"
        )
        print(f"  {task_id}: Downloaded to {init_path}")

        # Verify the initial file
        result = await verification.verify_with_file(task_id, init_path)
        return (task_id, result)

    except Exception as e:
        return (task_id, VerificationResponse(
            score=0.0,
            verification_type="error",
            success=False,
            error=str(e)
        ))


async def main():
    benchmark = BenchmarkClient(base_url=BENCHMARK_BASE_URL, bearer_token=BEARER_TOKEN)
    verification = VerificationClient(
        base_url=VERIFICATION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    # Download and verify multiple tasks in parallel
    print(f"Downloading and verifying {len(TASK_IDS)} tasks in parallel...")
    results = await asyncio.gather(*[
        download_and_verify_task(benchmark, verification, task_id)
        for task_id in TASK_IDS
    ])

    # Summarize
    total_score = sum(r.score for _, r in results)
    avg_score = total_score / len(results)
    success_count = sum(1 for _, r in results if r.success)

    print("\nSummary:")
    print(f"  Average Score: {avg_score:.2f}")
    print(f"  Success Rate: {success_count}/{len(results)}")

    print("\nDetailed Results:")
    for task_id, result in results:
        status = '✓' if result.success else '✗'
        print(f"  {task_id}: {result.score:.2f} {status}")
        if result.error:
            print(f"    Error: {result.error}")

    await benchmark.close()
    await verification.close()


if __name__ == "__main__":
    asyncio.run(main())
