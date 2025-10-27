"""
Complete task workflow example using all clients.

This example demonstrates the full workflow: fetch task, create session, execute code,
get output, and verify with annotation.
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
SESSION_ID = "task-001-solve"
SPREADSHEET_TYPE = "spreadjs"
ANNOTATED_OUTPUT = "annotated.xlsx"


async def main():
    print("=" * 60)
    print("Complete Task Workflow Example")
    print("=" * 60)

    # 1. Get task
    print("\n[1/6] Fetching task definition...")
    benchmark = BenchmarkClient(
        base_url=BENCHMARK_BASE_URL,
        bearer_token=BEARER_TOKEN
    )
    task = await benchmark.get_task_definition(TASK_ID)
    print(f"  Task ID: {TASK_ID}")
    print(f"  Query: {task.user_query}")

    # 2. Create session
    print("\n[2/6] Creating session with task file...")
    session_client = SheetSessionClient(
        base_url=SESSION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )
    init_url = benchmark.get_file_url(task.initial_file)
    await session_client.create_session(
        session_id=SESSION_ID,
        spreadsheet_type=SPREADSHEET_TYPE,
        init_file_url=init_url
    )
    await session_client.wait_for_ready(SESSION_ID)
    print(f"  Session ready: {SESSION_ID}")

    # 3. Execute solution
    print("\n[3/6] Executing solution...")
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
    print(f"  Status: {result.content.status}")
    print(f"  Detail: {result.content.detail}")

    # 4. Get output
    print("\n[4/6] Downloading output checkpoint...")
    output_bytes = await agent.get_checkpoint("solution-1")
    print(f"  Output size: {len(output_bytes)} bytes")

    # 5. Verify
    print("\n[5/6] Verifying output...")
    verification = VerificationClient(
        base_url=VERIFICATION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )
    verify_result = await verification.verify_with_bytes(
        task_id=TASK_ID,
        file_bytes=output_bytes,
        annotate_file_path=ANNOTATED_OUTPUT
    )

    print(f"  Score: {verify_result.score}")
    print(f"  Success: {verify_result.success}")
    print(f"  Verification Type: {verify_result.verification_type}")
    print(f"  Annotated file saved to: {ANNOTATED_OUTPUT}")

    # 6. Clean up
    print("\n[6/6] Cleaning up...")
    await session_client.delete_session(SESSION_ID)
    await benchmark.close()
    await session_client.close()
    await agent.close()
    await verification.close()
    print("  Cleanup complete")

    print("\n" + "=" * 60)
    print("Workflow Complete!")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
