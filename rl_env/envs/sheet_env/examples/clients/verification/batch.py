"""
Batch verification example using VerificationClient.

This example demonstrates how to verify multiple tasks concurrently.
"""
import asyncio
from sheet_env_sdk.clients.verification import VerificationClient
from sheet_env_sdk.models import VerificationResponse

# Configuration - modify these to use different services
VERIFICATION_BASE_URL = "https://shortcut-longdev--verification-service-verification-api.modal.run"
BEARER_TOKEN = "iloveshortcutai"
OUTPUT_DIR = "outputs"  # Directory containing output files

# List of (task_id, file_path) tuples to verify
TASKS_TO_VERIFY = [
    ("task-001", f"{OUTPUT_DIR}/task-001.xlsx"),
    ("task-002", f"{OUTPUT_DIR}/task-002.xlsx"),
    ("task-003", f"{OUTPUT_DIR}/task-003.xlsx"),
]


async def verify_task(verification, task_id, file_path):
    """Verify a single task and handle errors."""
    try:
        result = await verification.verify_with_file(task_id, file_path)
        return (task_id, result)
    except Exception as e:
        return (task_id, VerificationResponse(
            score=0.0,
            verification_type="error",
            success=False,
            error=str(e)
        ))


async def main():
    verification = VerificationClient(
        base_url=VERIFICATION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    # Verify multiple tasks
    print(f"Verifying {len(TASKS_TO_VERIFY)} tasks in parallel...")
    results = await asyncio.gather(*[
        verify_task(verification, tid, fpath)
        for tid, fpath in TASKS_TO_VERIFY
    ])

    # Summarize
    total_score = sum(r.score for _, r in results)
    avg_score = total_score / len(results)
    success_count = sum(1 for _, r in results if r.success)

    print(f"\nSummary:")
    print(f"  Average Score: {avg_score:.2f}")
    print(f"  Success Rate: {success_count}/{len(results)}")

    print(f"\nDetailed Results:")
    for task_id, result in results:
        status = '✓' if result.success else '✗'
        print(f"  {task_id}: {result.score:.2f} {status}")
        if result.error:
            print(f"    Error: {result.error}")

    await verification.close()


if __name__ == "__main__":
    asyncio.run(main())
