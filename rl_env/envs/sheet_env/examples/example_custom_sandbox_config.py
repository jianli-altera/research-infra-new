#!/usr/bin/env python3
"""
Example: Configure sandbox infrastructure (timeout, CPU, memory).

This example shows how to customize sandbox infrastructure parameters
using environment variables or Config object.
"""

import asyncio
import logging

from sheet_env_sdk.config import Config
from rl_env.envs.sheet_env.sheet_env_client import SpreadsheetEnv

# Configure logging to see what's happening
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

init_file = "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx"


async def main():
    # Method 1: Configure via Config object
    config = Config(
        sandbox_timeout=24 * 60 * 60,  # 24 hours (default: 12 hours)
        sandbox_cpu=4,                  # 4 CPU cores (default: 3)
        sandbox_memory=4096,           # 4GB RAM (default: 2048 MB)
    )

    # Create environment with custom config
    env = SpreadsheetEnv(initial_file_path=init_file, config=config)

    # Setup session - will use sandbox parameters from config
    success = await env.setup(timeout_seconds=120)
    assert success, "Failed to setup session"
    print(f"✅ Session {env.session_id} is ready")
    print(f"   Sandbox timeout: {config.sandbox_timeout}s ({config.sandbox_timeout / 3600:.1f} hours)")
    print(f"   Sandbox CPU: {config.sandbox_cpu} cores")
    print(f"   Sandbox memory: {config.sandbox_memory} MB")

    # Execute simple code
    code = """async function execute() {
        console.log("Hello from spreadsheet with custom sandbox config!");
        const sheet = workbook.getActiveSheet();
        sheet.setCell("A1", "Custom Config Test");
        return "Success!";
    }
    """

    result = await env.execute_code(code)
    print(f"Execution result: {result}")

    # Cleanup
    await env.teardown()
    await env.close()


async def main_with_env_vars():
    """
    Method 2: Configure via environment variables.

    Set these environment variables before running:
        export SHEET_ENV_SANDBOX_TIMEOUT=86400  # 24 hours
        export SHEET_ENV_SANDBOX_CPU=4
        export SHEET_ENV_SANDBOX_MEMORY=4096

    Or create a .env file with:
        SHEET_ENV_SANDBOX_TIMEOUT=86400
        SHEET_ENV_SANDBOX_CPU=4
        SHEET_ENV_SANDBOX_MEMORY=4096
    """
    # Config will automatically load from environment variables
    config = Config()

    env = SpreadsheetEnv(initial_file_path=init_file, config=config)

    success = await env.setup(timeout_seconds=120)
    assert success, "Failed to setup session"
    print(f"✅ Session {env.session_id} is ready (using env vars)")
    print(f"   Sandbox timeout: {config.sandbox_timeout}s")
    print(f"   Sandbox CPU: {config.sandbox_cpu} cores")
    print(f"   Sandbox memory: {config.sandbox_memory} MB")

    await env.teardown()
    await env.close()


if __name__ == "__main__":
    # Run example with explicit config
    print("=== Running with explicit Config ===")
    asyncio.run(main())

    # Uncomment to run with env vars
    # print("\n=== Running with environment variables ===")
    # asyncio.run(main_with_env_vars())
