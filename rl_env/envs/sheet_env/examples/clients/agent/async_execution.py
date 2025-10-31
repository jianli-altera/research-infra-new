"""
Example demonstrating blocking vs non-blocking code execution using AgentClient.

This example shows the low-level AgentClient API:
- Blocking: execute_code() waits for result
- Non-blocking: submit_code() + get_result()

For high-level API (SpreadsheetEnv), see example_async_execution.py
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
SESSION_ID = "my-async-session-20251028"
SPREADSHEET_TYPE = "spreadjs"


async def blocking_execution_example(agent: AgentClient, session_id: str):
    """Example of traditional blocking execution."""
    print("\n=== Blocking Execution Example ===")

    code = """
    async function execute(): Promise<void> {
        const sheet = workbook.getActiveSheet();
        sheet.setCell("A1", "Blocking mode");
        console.log("Executed in blocking mode");
    }
    """

    # execute_code() waits for result
    result = await agent.execute_code(
        code=code,
        tool_call_id="blocking-call-1",
        session_id=session_id,
    )

    print(f"Status: {result.content.status}")
    print(f"Detail: {result.content.detail}")
    print(f"Logs: {result.content.logs}")


async def non_blocking_execution_example(agent: AgentClient, session_id: str):
    """Example of non-blocking execution with manual polling using submit_code (recommended)."""
    print("\n=== Non-Blocking Execution Example (submit_code) ===")

    code = """
    async function execute(): Promise<void> {
        const sheet = workbook.getActiveSheet();
        sheet.setCell("A2", "Non-blocking mode");
        console.log("Executed in non-blocking mode");
    }
    """

    # Recommended: Use submit_code for non-blocking execution
    tool_call_id = await agent.submit_code(
        code=code,
        tool_call_id="non-blocking-call-1",
        session_id=session_id,
    )

    print(f"Submitted code execution, got tool_call_id: {tool_call_id}")

    # Do other work here if needed...
    print("Doing other work while code executes...")
    await asyncio.sleep(1)

    # Poll for result when ready
    print("Now polling for result...")
    result = await agent.get_result(tool_call_id=tool_call_id, timeout=30)

    print(f"Status: {result.content.status}")
    print(f"Detail: {result.content.detail}")
    print(f"Logs: {result.content.logs}")


async def parallel_execution_example(agent: AgentClient, session_id: str):
    """Example of executing multiple operations in parallel using submit_code."""
    print("\n=== Parallel Execution Example (submit_code) ===")

    # Submit multiple executions without waiting
    tool_call_ids = []

    for i in range(3):
        code = f"""
        async function execute(): Promise<void> {{
            const sheet = workbook.getActiveSheet();
            sheet.setCell("B{i + 1}", "Parallel task {i + 1}");
            console.log("Parallel task {i + 1} executed");
        }}
        """

        tool_call_id = await agent.submit_code(
            code=code,
            tool_call_id=f"parallel-call-{i}",
            session_id=session_id,
        )
        tool_call_ids.append(tool_call_id)
        print(f"Submitted parallel task {i + 1}")

    # Wait for all results
    print("\nWaiting for all parallel tasks to complete...")
    results = await asyncio.gather(
        *[agent.get_result(tool_call_id, timeout=30) for tool_call_id in tool_call_ids]
    )

    for i, result in enumerate(results):
        print(f"Task {i + 1}: {result.content.status} - {result.content.detail}")


async def main():
    # Create session
    session = SheetSessionClient(base_url=SESSION_BASE_URL, bearer_token=BEARER_TOKEN)

    print("Creating session...")
    await session.create_session(
        session_id=SESSION_ID,
        spreadsheet_type=SPREADSHEET_TYPE,
        init_file_url=INIT_FILE_URL,
        agent_url=AGENT_BASE_URL,
    )
    await session.wait_for_ready(SESSION_ID)
    print(f"Session {SESSION_ID} is ready")

    # Create agent client
    agent = AgentClient(base_url=AGENT_BASE_URL, bearer_token=BEARER_TOKEN)

    try:
        # Run examples
        await blocking_execution_example(agent, SESSION_ID)
        await non_blocking_execution_example(agent, SESSION_ID)
        await parallel_execution_example(agent, SESSION_ID)

        print("\n=== All examples completed successfully! ===")

    finally:
        # Clean up
        print("\nCleaning up...")
        await session.delete_session(SESSION_ID)
        await agent.close()
        await session.close()
        print("Done!")


if __name__ == "__main__":
    asyncio.run(main())
