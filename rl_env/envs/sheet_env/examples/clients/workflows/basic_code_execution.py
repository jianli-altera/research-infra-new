"""
Basic code execution workflow example.

This example demonstrates the simplest workflow: create session and execute code.
"""
import asyncio
from sheet_env_sdk.clients.agent import AgentClient
from sheet_env_sdk.clients.session import SheetSessionClient

# Configuration - modify these to use different services
SESSION_BASE_URL = "https://fairies-training2--multicut-server-multicut-server.modal.run"
AGENT_BASE_URL = "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run"
BEARER_TOKEN = "iloveshortcutai"
SESSION_ID = "my-session"
SPREADSHEET_TYPE = "spreadjs"


async def main():
    # Create session
    session = SheetSessionClient(
        base_url=SESSION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    await session.create_session(
        session_id=SESSION_ID,
        spreadsheet_type=SPREADSHEET_TYPE
    )
    await session.wait_for_ready(SESSION_ID)
    print(f"Session {SESSION_ID} is ready")

    # Execute code
    agent = AgentClient(
        base_url=AGENT_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    result = await agent.execute_code(
        code="""
        async function execute() {
            const sheet = await workbook.getActiveSheet();
            await sheet.getCell('A1').setValue('Hello World');
            return 'success';
        }
        """,
        tool_call_id="task-1",
        session_id=SESSION_ID
    )

    print(f"Execution Status: {result.content.status}")
    print(f"Result: {result.content.detail}")

    # Clean up
    await session.delete_session(SESSION_ID)
    await agent.close()
    await session.close()
    print("Cleanup complete")


if __name__ == "__main__":
    asyncio.run(main())
