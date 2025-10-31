"""
Basic code execution example using AgentClient.

This example demonstrates how to execute JavaScript code in a spreadsheet environment.

For non-blocking execution and parallel operations, see async_execution.py
"""

import asyncio
from getpass import getuser

from sheet_env_sdk.clients.agent import AgentClient
from sheet_env_sdk.clients.session import SheetSessionClient

# Configuration - modify these to use different services
SESSION_BASE_URL = "https://fairies-training2--spreadsheet-session-api-session-api.modal.run"
AGENT_BASE_URL = "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run/agents"
INIT_FILE_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx"
BEARER_TOKEN = getuser()
SESSION_ID = "my-session"
SPREADSHEET_TYPE = "spreadjs"


async def main():
    # Create session
    session = SheetSessionClient(base_url=SESSION_BASE_URL, bearer_token=BEARER_TOKEN)

    await session.create_session(
        session_id=SESSION_ID,
        spreadsheet_type=SPREADSHEET_TYPE,
        init_file_url=INIT_FILE_URL,
        agent_url=AGENT_BASE_URL,
    )
    await session.wait_for_ready(SESSION_ID)
    print(f"Session {SESSION_ID} is ready")

    # Execute code
    agent = AgentClient(base_url=AGENT_BASE_URL, bearer_token=BEARER_TOKEN)

    result = await agent.execute_code(
        code="""
        async function execute(): Promise<void> {
            const sheet = workbook.getActiveSheet();
            sheet.setCell("D1", 1);
        }
        """,
        tool_call_id="task-1",
        session_id=SESSION_ID,
    )

    print(f"Status: {result.content.status}")
    print(f"Detail: {result.content.detail}")

    # Clean up
    await session.delete_session(SESSION_ID)
    await agent.close()
    await session.close()


if __name__ == "__main__":
    asyncio.run(main())
