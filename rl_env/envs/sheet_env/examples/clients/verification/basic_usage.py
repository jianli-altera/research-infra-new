"""
Basic verification example using VerificationClient.

This example demonstrates how to verify a spreadsheet output against a golden file.
"""
import asyncio
from sheet_env_sdk.clients.verification import VerificationClient

# Configuration - modify these to use different services
VERIFICATION_BASE_URL = "https://shortcut-longdev--verification-service-verification-api.modal.run"
BEARER_TOKEN = "iloveshortcutai"
TASK_ID = "task-001"
OUTPUT_FILE = "output.xlsx"


async def main():
    verification = VerificationClient(
        base_url=VERIFICATION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    # Verify a file
    print(f"Verifying {OUTPUT_FILE} for task {TASK_ID}...")
    result = await verification.verify_with_file(
        task_id=TASK_ID,
        file_path=OUTPUT_FILE
    )

    print(f"\nResults:")
    print(f"  Score: {result.score}")
    print(f"  Success: {result.success}")
    print(f"  Type: {result.verification_type}")

    if result.error:
        print(f"  Error: {result.error}")

    await verification.close()


if __name__ == "__main__":
    asyncio.run(main())
