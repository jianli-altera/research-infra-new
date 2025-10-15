#!/usr/bin/env python3
"""
Example: Execute code and verify the output.
"""

import asyncio
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

from rl_env.envs.sheet_env.sheet_env_client import SpreadsheetEnv

# setting this to None will use a random VM
PINNED_VM_ID = "aws-i-01b333323c334ed30"


async def main():
    task_id = "Task_3"

    # Create environment from task
    env, task_def = await SpreadsheetEnv.from_task(task_id)

    # Setup
    await env.setup(timeout_seconds=120, vm_id=PINNED_VM_ID)
    print(f"Task: {task_def['user_query']}")

    # Execute solution
    solution_code = """async function execute() {
        const sheet = await workbook.getActiveSheet();
        await sheet.getCell('A1').setValue('Solution');
        console.log("Solution applied");
        return "completed";
    }
    """

    result = await env.execute_code(solution_code)
    print(f"Execution: {result['content']['status']}")

    # Save output file
    checkpoint_id = env.tool_call_sequence[-1]
    output_bytes = await env.get_checkpoint(checkpoint_id)
    output_file = Path(f"{task_id}_output.xlsx")
    output_file.write_bytes(output_bytes)
    print(f"Saved to: {output_file}")

    # Verify output
    verification_result = await env.verify_with_file(
        task_id=task_id,
        file_path=output_file,
    )

    print("\nVerification:")
    print(f"  Success: {verification_result['success']}")
    print(f"  Score: {verification_result['score']:.2%}")
    print(f"  Type: {verification_result['verification_type']}")

    # Cleanup
    await env.teardown()
    await env.close()


if __name__ == "__main__":
    asyncio.run(main())
