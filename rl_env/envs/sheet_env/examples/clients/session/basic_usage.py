"""
Basic session management example using SheetSessionClient.

This example demonstrates how to create, wait for, and delete a session.
"""
import asyncio
from sheet_env_sdk.clients.session import SheetSessionClient

# Configuration - modify these to use different services
SESSION_BASE_URL = "https://fairies-training2--multicut-server-multicut-server.modal.run"
BEARER_TOKEN = "iloveshortcutai"
SESSION_ID = "my-session"
SPREADSHEET_TYPE = "spreadjs"
INIT_FILE_URL = "https://example.com/template.xlsx"  # Optional - set to None to start with blank sheet
TIMEOUT_SECONDS = 120


async def main():
    session_client = SheetSessionClient(
        base_url=SESSION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    # Create session
    session_info = await session_client.create_session(
        session_id=SESSION_ID,
        spreadsheet_type=SPREADSHEET_TYPE,
        init_file_url=INIT_FILE_URL
    )
    print(f"Created session: {session_info['session_id']}")

    # Wait for ready
    is_ready = await session_client.wait_for_ready(
        SESSION_ID,
        timeout_seconds=TIMEOUT_SECONDS
    )

    if is_ready:
        print("Session is ready!")
        # Work with the session...
        session_status = await session_client.get_session(SESSION_ID)
        print(f"Session status: {session_status.status}")
    else:
        print("Session did not become ready in time")

    # Clean up
    await session_client.delete_session(SESSION_ID)
    print("Session deleted")
    await session_client.close()


if __name__ == "__main__":
    asyncio.run(main())
