#!/usr/bin/env python3
"""
Example: Load a task and work with it.
"""

import asyncio
import logging
from pathlib import Path

from rl_env.envs.sheet_env.sheet_env_client import SpreadsheetEnv

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)


# setting this to None will use a random VM
# PINNED_VM_ID = "aws-i-01b333323c334ed30"
PINNED_VM_ID = None


async def main():
    task_id = "Task_3"

    # Create environment from task
    env, task_def = await SpreadsheetEnv.from_task(task_id)

    print(f"Task: {task_def['user_query']}")
    print(f"Initial file: {task_def['initial_file']}")

    # Setup session
    success = await env.setup(timeout_seconds=120, vm_id=PINNED_VM_ID)
    assert success, "Failed to setup session"

    # Execute task-specific code
    code = """async function execute() {
        const sheet = await workbook.getActiveSheet();
        console.log("Processing task...");
        // Your task solution here
        return "Task completed";
    }
    """

    result = await env.execute_code(code)
    print(f"Execution status: {result['content']['status']}")

    # Get checkpoint (output file)
    if env.tool_call_sequence:
        checkpoint_id = env.tool_call_sequence[-1]
        output_bytes = await env.get_checkpoint(checkpoint_id)

        output_file = Path(f"{task_id}_output.xlsx")
        output_file.write_bytes(output_bytes)
        print(f"Saved output to: {output_file}")

    # Cleanup
    await env.teardown()
    await env.close()


if __name__ == "__main__":
    asyncio.run(main())
