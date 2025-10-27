"""
Checkpoint management example using AgentClient.

This example demonstrates how to create, save, and restore checkpoints.
"""
import asyncio
from sheet_env_sdk.clients.agent import AgentClient
from sheet_env_sdk.clients.session import SheetSessionClient

# Configuration - modify these to use different services
SESSION_BASE_URL = "https://fairies-training2--multicut-server-multicut-server.modal.run"
AGENT_BASE_URL = "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run"
BEARER_TOKEN = "iloveshortcutai"
SESSION_ID = "checkpoint-demo"
SPREADSHEET_TYPE = "spreadjs"
CHECKPOINT_FILE = "checkpoint.xlsx"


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

    # Step 1: Execute first operation
    checkpoints = []
    result1 = await agent.execute_code(
        code="""
        async function execute() {
            const sheet = await workbook.getActiveSheet();
            await sheet.getCell('A1').setValue('Step 1');
            return 'Step 1 complete';
        }
        """,
        tool_call_id="step-1",
        session_id=SESSION_ID
    )
    checkpoints.append("step-1")
    print(f"Step 1: {result1.content.status}")

    # Step 2: Execute second operation
    result2 = await agent.execute_code(
        code="""
        async function execute() {
            const sheet = await workbook.getActiveSheet();
            await sheet.getCell('A2').setValue('Step 2');
            return 'Step 2 complete';
        }
        """,
        tool_call_id="step-2",
        session_id=SESSION_ID
    )
    checkpoints.append("step-2")
    print(f"Step 2: {result2.content.status}")

    # Download checkpoint
    checkpoint_bytes = await agent.get_checkpoint("step-2")
    if checkpoint_bytes:
        with open(CHECKPOINT_FILE, "wb") as f:
            f.write(checkpoint_bytes)
        print(f"Checkpoint saved to {CHECKPOINT_FILE}: {len(checkpoint_bytes)} bytes")

    # Restore to previous checkpoint (example - uncomment to try)
    # if result2.content.status == "ERROR":
    #     await agent.restore_checkpoint("restore-1", checkpoints[-2], SESSION_ID)
    #     print("Restored to previous checkpoint")

    # Clean up
    await session.delete_session(SESSION_ID)
    await agent.close()
    await session.close()


if __name__ == "__main__":
    asyncio.run(main())
