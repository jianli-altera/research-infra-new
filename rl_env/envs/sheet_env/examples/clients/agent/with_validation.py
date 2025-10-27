"""
Code execution with validation using AgentClient.

This example demonstrates how to execute code with input validation.
"""
import asyncio
from sheet_env_sdk.clients.agent import AgentClient
from sheet_env_sdk.clients.session import SheetSessionClient

# Configuration - modify these to use different services
SESSION_BASE_URL = "https://fairies-training2--multicut-server-multicut-server.modal.run"
AGENT_BASE_URL = "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run"
BEARER_TOKEN = "iloveshortcutai"
SESSION_ID = "validation-demo"
SPREADSHEET_TYPE = "spreadjs"
TIMEOUT_SECONDS = 60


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

    # Execute code with validation
    agent = AgentClient(
        base_url=AGENT_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    code = """
    async function execute() {
        const sheet = await workbook.getActiveSheet();
        const value = await sheet.getCell('A1').getValue();
        if (typeof value !== 'number') {
            throw new Error('Cell A1 must contain a number');
        }
        await sheet.getCell('B1').setValue(value * 2);
        return `Calculated: ${value} * 2 = ${value * 2}`;
    }
    """

    result = await agent.execute_code(
        code=code,
        tool_call_id="calc-1",
        session_id=SESSION_ID,
        timeout=TIMEOUT_SECONDS
    )

    print(f"Status: {result.content.status}")
    print(f"Detail: {result.content.detail}")
    if result.content.logs:
        print(f"Logs: {result.content.logs}")

    # Clean up
    await session.delete_session(SESSION_ID)
    await agent.close()
    await session.close()


if __name__ == "__main__":
    asyncio.run(main())
