#!/usr/bin/env python3
"""
Example: Benchmark code execution performance.
Similar to spreadsheet_env_test.py
"""

import asyncio
import logging
import time
from dataclasses import dataclass

from sheet_env_sdk.v0 import SpreadsheetEnv

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)


# setting this to None will use a random VM
# PINNED_VM_ID = "aws-i-01b333323c334ed30"
PINNED_VM_ID = None


@dataclass
class BenchmarkStats:
    n: int
    avg_s: float
    min_s: float
    max_s: float


async def benchmark_execute(env: SpreadsheetEnv, code: str, num_runs: int = 10):
    """Benchmark code execution."""
    durations = []

    for i in range(num_runs):
        start = time.perf_counter()
        result = await env.execute_code(code)
        elapsed = time.perf_counter() - start

        durations.append(elapsed)
        status = result.content.status
        print(f"Run {i + 1}/{num_runs}: {elapsed:.4f}s ({status})")

    return BenchmarkStats(
        n=num_runs,
        avg_s=sum(durations) / len(durations),
        min_s=min(durations),
        max_s=max(durations),
    )


async def main():
    task_id = "Task_3"

    # Create and setup environment
    env, task_def = await SpreadsheetEnv.from_task(task_id)
    # env.use_proxy = False  # this makes things much faster
    await env.setup(timeout_seconds=120, vm_id=PINNED_VM_ID)

    print(f"Task: {task_def.user_query}\n")

    # Benchmark simple operation
    code = """async function execute() {
        const sheet = await workbook.getActiveSheet();
        console.log("Benchmark test");
        return "success";
    }
    """

    stats = await benchmark_execute(env, code, num_runs=10)

    print("\nBenchmark Results:")
    print(f"  Runs: {stats.n}")
    print(f"  Average: {stats.avg_s:.4f}s")
    print(f"  Min: {stats.min_s:.4f}s")
    print(f"  Max: {stats.max_s:.4f}s")

    # Cleanup
    await env.teardown()
    await env.close()


if __name__ == "__main__":
    asyncio.run(main())
