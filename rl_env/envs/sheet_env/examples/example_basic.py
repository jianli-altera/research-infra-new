#!/usr/bin/env python3
"""
Basic example: Create a session and execute simple code.
"""

import asyncio
import logging

# If you copy sheet_env_client somewhere, you may want to change the import path.
from rl_env.envs.sheet_env.sheet_env_client import SpreadsheetEnv

# Configure logging to see what's happening
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

init_file = "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx"

# setting this to None will use a random VM
# PINNED_VM_ID = "aws-i-01b333323c334ed30"
PINNED_VM_ID = None


async def main():
    # Create environment
    env = SpreadsheetEnv(initial_file_path=init_file)

    # Setup session
    success = await env.setup(timeout_seconds=120, poll_seconds=1, vm_id=PINNED_VM_ID)
    assert success, "Failed to setup session"
    print(f"✅ Session {env.session_id} is ready")

    # Execute simple code
    code = """async function execute() {
        console.log("Hello from spreadsheet!");
        const sheet = workbook.getActiveSheet();
        sheet.setCell("D1", 1);
        return "Hello, world!";
    }
    """

    result = await env.execute_code(code)
    print(f"result: {result}")

    # Get workbook summary
    summary = await env.get_workbook_summary()
    print(f"Workbook summary:\n{summary}")

    checkpoint = await env.get_checkpoint(None)
    with open("checkpoint.xlsx", "wb") as f:
        f.write(checkpoint)
    print("Saved checkpoint to checkpoint.xlsx")

    # Cleanup
    await env.teardown()
    await env.close()


if __name__ == "__main__":
    asyncio.run(main())
