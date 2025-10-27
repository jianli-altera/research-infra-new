"""
Session creation with task file using SheetSessionClient and BenchmarkClient.

This example demonstrates how to load a task file into a session.
"""
import asyncio
from sheet_env_sdk.clients.benchmark import BenchmarkClient
from sheet_env_sdk.clients.session import SheetSessionClient

# Configuration - modify these to use different services
BENCHMARK_BASE_URL = "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"
SESSION_BASE_URL = "https://fairies-training2--multicut-server-multicut-server.modal.run"
BEARER_TOKEN = "iloveshortcutai"
TASK_ID = "task-001"
SESSION_ID = "task-001-session"
SPREADSHEET_TYPE = "spreadjs"


async def main():
    # Fetch task
    benchmark = BenchmarkClient(
        base_url=BENCHMARK_BASE_URL,
        bearer_token=BEARER_TOKEN
    )
    task = await benchmark.get_task_definition(TASK_ID)
    print(f"Task query: {task.user_query}")

    # Get initial file URL
    init_file_url = benchmark.get_file_url(task.initial_file)
    print(f"Initial file URL: {init_file_url}")

    # Create session with task file
    session_client = SheetSessionClient(
        base_url=SESSION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )
    session = await session_client.create_session(
        session_id=SESSION_ID,
        spreadsheet_type=SPREADSHEET_TYPE,
        init_file_url=init_file_url
    )

    await session_client.wait_for_ready(SESSION_ID)
    print(f"Ready to work on: {task.user_query}")

    # Clean up
    await session_client.delete_session(SESSION_ID)
    await benchmark.close()
    await session_client.close()


if __name__ == "__main__":
    asyncio.run(main())
