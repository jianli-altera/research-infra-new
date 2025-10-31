"""
Example demonstrating blocking vs non-blocking execution using the high-level SDK.

This example shows how to use the SpreadsheetEnv with blocking and non-blocking modes.
"""

import asyncio
from getpass import getuser

from sheet_env_sdk.config import Config
from sheet_env_sdk.v0 import SpreadsheetEnv

# Configuration
SESSION_BASE_URL = "https://fairies-training2--spreadsheet-session-api-session-api.modal.run"
AGENT_BASE_URL = "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run/agents"
BEARER_TOKEN = getuser()
init_file = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx"


async def blocking_mode_example():
    """Traditional blocking mode - wait for each operation to complete."""
    print("\n=== Blocking Mode Example ===")

    env = SpreadsheetEnv(
        session_id="blocking-env-20251028",
        config=Config(
            session_base_url=SESSION_BASE_URL,
            agent_base_url=AGENT_BASE_URL,
            bearer_token=BEARER_TOKEN,
        ),
        spreadsheet_type="spreadjs",
        initial_file_path=init_file,
    )
    success = await env.setup(timeout_seconds=120, poll_seconds=1)
    assert success, "Failed to setup session"
    print(f"✅ Session {env.session_id} is ready")

    try:
        # Execute code and wait for result (default behavior)
        result = await env.execute_code(
            code="""
            async function execute() {
                const sheet = workbook.getActiveSheet();
                sheet.setCell("A1", "Hello from blocking mode");
                console.log("Blocking execution complete");
            }
            """
        )

        print(f"Status: {result.content.status}")
        print(f"Logs: {result.content.logs}")

    finally:
        await env.teardown()


async def non_blocking_mode_example():
    """Non-blocking mode - use submit_code and poll later (recommended)."""
    print("\n=== Non-Blocking Mode Example (submit_code) ===")

    env = SpreadsheetEnv(
        session_id="non-blocking-env-20251028",
        config=Config(
            session_base_url=SESSION_BASE_URL,
            agent_base_url=AGENT_BASE_URL,
            bearer_token=BEARER_TOKEN,
        ),
        spreadsheet_type="spreadjs",
        initial_file_path=init_file,
    )
    success = await env.setup(timeout_seconds=120, poll_seconds=1)
    assert success, "Failed to setup session"
    print(f"✅ Session {env.session_id} is ready")

    try:
        # Submit code without waiting (recommended API)
        tool_call_id = await env.submit_code(
            code="""
            async function execute() {
                const sheet = workbook.getActiveSheet();
                sheet.setCell("A1", "Hello from non-blocking mode");
                console.log("Non-blocking execution complete");
            }
            """
        )

        print(f"Code submitted, got tool_call_id: {tool_call_id}")
        print("Doing other work...")
        await asyncio.sleep(1)

        # Poll for result when ready
        print("Polling for result...")
        result = await env.get_result(tool_call_id, timeout=30)

        print(f"Status: {result.content.status}")
        print(f"Logs: {result.content.logs}")

    finally:
        await env.teardown()


async def parallel_operations_example():
    """Execute multiple operations in parallel using submit_code."""
    print("\n=== Parallel Operations Example (submit_code) ===")

    env = SpreadsheetEnv(
        session_id="parallel-env-20251028",
        config=Config(
            session_base_url=SESSION_BASE_URL,
            agent_base_url=AGENT_BASE_URL,
            bearer_token=BEARER_TOKEN,
        ),
        spreadsheet_type="spreadjs",
    )
    success = await env.setup(timeout_seconds=120, poll_seconds=1)
    assert success, "Failed to setup session"
    print(f"✅ Session {env.session_id} is ready")

    try:
        # Submit multiple operations without waiting
        tool_call_ids = []

        for i in range(3):
            tool_call_id = await env.submit_code(
                code=f"""
                async function execute() {{
                    const sheet = workbook.getActiveSheet();
                    sheet.setCell("B{i + 1}", "Parallel task {i + 1}");
                    console.log("Task {i + 1} complete");
                }}
                """
            )
            tool_call_ids.append(tool_call_id)
            print(f"Submitted task {i + 1}")

        # Wait for all results
        print("\nWaiting for all tasks to complete...")
        results = await asyncio.gather(*[env.get_result(tid, timeout=30) for tid in tool_call_ids])

        for i, result in enumerate(results):
            print(f"Task {i + 1}: {result.content.status}")

    finally:
        await env.teardown()


async def mixed_mode_example():
    """Mix blocking and non-blocking operations."""
    print("\n=== Mixed Mode Example ===")

    env = SpreadsheetEnv(
        session_id="mixed-env-20251028",
        config=Config(
            session_base_url=SESSION_BASE_URL,
            agent_base_url=AGENT_BASE_URL,
            bearer_token=BEARER_TOKEN,
        ),
        spreadsheet_type="spreadjs",
    )
    success = await env.setup(timeout_seconds=120, poll_seconds=1)
    assert success, "Failed to setup session"
    print(f"✅ Session {env.session_id} is ready")

    try:
        # Blocking operation first
        print("Step 1: Setup (blocking)")
        result = await env.execute_code(
            code="""
            async function execute() {
                const sheet = workbook.getActiveSheet();
                sheet.setCell("A1", "Setup complete");
            }
            """
        )
        print(f"Setup: {result.content.status}")

        # Non-blocking operations using submit_code
        print("\nStep 2: Submit multiple operations (non-blocking)")
        tid1 = await env.submit_code(
            code="""
            async function execute() {
                const sheet = workbook.getActiveSheet();
                sheet.setCell("A2", "Task 1");
            }
            """
        )

        tid2 = await env.submit_code(
            code="""
            async function execute() {
                const sheet = workbook.getActiveSheet();
                sheet.setCell("A3", "Task 2");
            }
            """
        )

        # Wait for both
        print("\nStep 3: Wait for results")
        r1, r2 = await asyncio.gather(
            env.get_result(tid1, timeout=30),
            env.get_result(tid2, timeout=30),
        )

        print(f"Task 1: {r1.content.status}")
        print(f"Task 2: {r2.content.status}")

        # Final blocking operation
        print("\nStep 4: Finalize (blocking)")
        result = await env.execute_code(
            code="""
            async function execute() {
                const sheet = workbook.getActiveSheet();
                sheet.setCell("A4", "All done!");
            }
            """
        )
        print(f"Finalize: {result.content.status}")

    finally:
        await env.teardown()


async def main():
    """Run all examples."""
    print("=" * 50)
    print("Async Execution Examples")
    print("=" * 50)

    await blocking_mode_example()
    await non_blocking_mode_example()
    await parallel_operations_example()
    await mixed_mode_example()

    print("\n" + "=" * 50)
    print("All examples completed!")
    print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
