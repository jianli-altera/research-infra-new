"""
Batch session management example using SheetSessionClient.

This example demonstrates how to create and manage multiple sessions concurrently.
"""

import asyncio
from getpass import getuser

from sheet_env_sdk.clients.session import SheetSessionClient

# Configuration - modify these to use different services
SESSION_BASE_URL = "https://fairies-training2--spreadsheet-session-api-session-api.modal.run"
BEARER_TOKEN = getuser()
SPREADSHEET_TYPE = "spreadjs"
NUM_SESSIONS = 5
SESSION_PREFIX = "batch-session"
TIMEOUT_SECONDS = 120


async def main():
    session_client = SheetSessionClient(base_url=SESSION_BASE_URL, bearer_token=BEARER_TOKEN)

    # Create multiple sessions
    session_ids = [f"{SESSION_PREFIX}-{i}" for i in range(NUM_SESSIONS)]

    print(f"Creating {NUM_SESSIONS} sessions...")
    create_tasks = [session_client.create_session(sid, SPREADSHEET_TYPE) for sid in session_ids]
    await asyncio.gather(*create_tasks)
    for sid in session_ids:
        print(f"Created {sid}")

    # Wait for all to be ready
    print("\nWaiting for sessions to be ready...")
    ready_tasks = [
        session_client.wait_for_ready(sid, timeout_seconds=TIMEOUT_SECONDS) for sid in session_ids
    ]
    results = await asyncio.gather(*ready_tasks)

    ready_sessions = [sid for sid, is_ready in zip(session_ids, results) if is_ready]
    print(f"\n{len(ready_sessions)} of {len(session_ids)} sessions ready")

    for sid, is_ready in zip(session_ids, results):
        status = "✓" if is_ready else "✗"
        print(f"  {sid}: {status}")

    # Work with ready sessions...
    # (your code here)

    # Clean up all
    print("\nCleaning up sessions...")
    delete_tasks = [session_client.delete_session(sid) for sid in session_ids]
    await asyncio.gather(*delete_tasks)
    for sid in session_ids:
        print(f"Deleted {sid}")

    await session_client.close()


if __name__ == "__main__":
    asyncio.run(main())
