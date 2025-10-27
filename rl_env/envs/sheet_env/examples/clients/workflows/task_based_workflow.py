"""
Task-based workflow example.

This example demonstrates how to work with benchmark tasks:
fetch task, create session with task file, execute solution, and verify.
"""
import asyncio
from sheet_env_sdk.clients.benchmark import BenchmarkClient
from sheet_env_sdk.clients.session import SheetSessionClient
from sheet_env_sdk.clients.agent import AgentClient
from sheet_env_sdk.clients.verification import VerificationClient

# Configuration - modify these to use different services
BENCHMARK_BASE_URL = "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"
SESSION_BASE_URL = "https://fairies-training2--multicut-server-multicut-server.modal.run"
AGENT_BASE_URL = "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run"
VERIFICATION_BASE_URL = "https://shortcut-longdev--verification-service-verification-api.modal.run"
BEARER_TOKEN = "iloveshortcutai"
TASK_ID = "task-001"
SESSION_ID = "task-session"
SPREADSHEET_TYPE = "spreadjs"


async def main():
    # Fetch task
    benchmark = BenchmarkClient(
        base_url=BENCHMARK_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    task = await benchmark.get_task_definition(TASK_ID)
    print(f"Task: {task.user_query}")

    init_url = benchmark.get_file_url(task.initial_file)

    # Create session with task file
    session = SheetSessionClient(
        base_url=SESSION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )
    await session.create_session(
        session_id=SESSION_ID,
        spreadsheet_type=SPREADSHEET_TYPE,
        init_file_url=init_url
    )
    await session.wait_for_ready(SESSION_ID)
    print(f"Session ready: {SESSION_ID}")

    # Execute solution
    agent = AgentClient(
        base_url=AGENT_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    # TODO: Replace this with your actual solution code
    solution_code = """
    async function execute() {
        const sheet = await workbook.getActiveSheet();
        // Your solution code here
        await sheet.getCell('A1').setValue('Solution');
        return 'Solution complete';
    }
    """

    result = await agent.execute_code(
        code=solution_code,
        tool_call_id="solution-1",
        session_id=SESSION_ID
    )
    print(f"Execution: {result.content.status}")

    # Get output
    output_bytes = await agent.get_checkpoint("solution-1")
    print(f"Output size: {len(output_bytes)} bytes")

    # Verify
    verification = VerificationClient(
        base_url=VERIFICATION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    verify_result = await verification.verify_with_bytes(
        task_id=TASK_ID,
        file_bytes=output_bytes
    )

    print(f"\nVerification Results:")
    print(f"  Score: {verify_result.score}")
    print(f"  Success: {verify_result.success}")

    # Clean up
    await session.delete_session(SESSION_ID)
    await benchmark.close()
    await verification.close()
    await agent.close()
    await session.close()
    print("\nCleanup complete")


if __name__ == "__main__":
    asyncio.run(main())
