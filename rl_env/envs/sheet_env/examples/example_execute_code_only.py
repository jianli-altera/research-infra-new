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


async def main():
    # Create environment
    env = SpreadsheetEnv(initial_file_path=None, session_id="test_run")

    # Execute simple code
    code = """async function execute() {
        console.log("Hello from spreadsheet!");
        return "Hello, world!";
    }
    """

    result = await env.execute_code(code)
    print(f"result: {result}")
    # print(f"Status: {result['content']['status']}")
    # print(f"Logs: {result['content'].get('logs', [])}")

    code = """async function execute(): Promise<void> {
        const sheet = workbook.getActiveSheet();
        sheet.setCell("D1", "Hello, World!");
    }
    """
    result = await env.execute_code(code)
    print(f"result: {result}")
    # print(f"Status: {result['content']['status']}")
    # print(f"Logs: {result['content'].get('logs', [])}")

    # # Get workbook summary
    # summary = await env.get_workbook_summary()
    # print(f"Workbook summary:\n{summary}")

    # Cleanup
    await env.teardown()
    await env.close()


if __name__ == "__main__":
    asyncio.run(main())
