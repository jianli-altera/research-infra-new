"""
Batch session management example using SheetSessionClient.

This example demonstrates how to create and manage multiple sessions concurrently.
"""
import asyncio
from sheet_env_sdk.clients.session import SheetSessionClient

# Configuration - modify these to use different services
SESSION_BASE_URL = "https://fairies-training2--multicut-server-multicut-server.modal.run"
BEARER_TOKEN = "iloveshortcutai"
SPREADSHEET_TYPE = "spreadjs"
NUM_SESSIONS = 5
SESSION_PREFIX = "batch-session"
TIMEOUT_SECONDS = 120


async def main():
    session_client = SheetSessionClient(
        base_url=SESSION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    # Create multiple sessions
    session_ids = [f"{SESSION_PREFIX}-{i}" for i in range(NUM_SESSIONS)]

    print(f"Creating {NUM_SESSIONS} sessions...")
    for sid in session_ids:
        await session_client.create_session(sid, SPREADSHEET_TYPE)
        print(f"Created {sid}")

    # Wait for all to be ready
    print(f"\nWaiting for sessions to be ready...")
    ready_tasks = [
        session_client.wait_for_ready(sid, timeout_seconds=TIMEOUT_SECONDS)
        for sid in session_ids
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
    print(f"\nCleaning up sessions...")
    for sid in session_ids:
        await session_client.delete_session(sid)
        print(f"Deleted {sid}")

    await session_client.close()


if __name__ == "__main__":
    asyncio.run(main())
