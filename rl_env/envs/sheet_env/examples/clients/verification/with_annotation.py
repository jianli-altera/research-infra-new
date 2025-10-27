"""
Verification with annotated output using VerificationClient.

This example demonstrates how to generate an annotated file highlighting differences.
"""
import asyncio
from sheet_env_sdk.clients.verification import VerificationClient

# Configuration - modify these to use different services
VERIFICATION_BASE_URL = "https://shortcut-longdev--verification-service-verification-api.modal.run"
BEARER_TOKEN = "iloveshortcutai"
TASK_ID = "task-001"
OUTPUT_FILE = "output.xlsx"
ANNOTATED_FILE = "annotated_output.xlsx"


async def main():
    verification = VerificationClient(
        base_url=VERIFICATION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    # Verify with annotated output (highlights differences)
    print(f"Verifying {OUTPUT_FILE} for task {TASK_ID}...")
    print(f"Generating annotated file: {ANNOTATED_FILE}")

    result = await verification.verify_with_file(
        task_id=TASK_ID,
        file_path=OUTPUT_FILE,
        annotate_file_path=ANNOTATED_FILE
    )

    print(f"\nResults:")
    print(f"  Score: {result.score}")
    print(f"  Success: {result.success}")
    print(f"  Annotated file saved to: {ANNOTATED_FILE}")
    print(f"\nOpen {ANNOTATED_FILE} to see differences highlighted")

    await verification.close()


if __name__ == "__main__":
    asyncio.run(main())
