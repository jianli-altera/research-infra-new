import asyncio
import time
from dataclasses import dataclass
from typing import Any, Optional

from rl_env.envs.spreadsheet_env import SpreadsheetEnv, get_task_definition


@dataclass
class BenchmarkStats:
    n: int
    avg_s: float
    min_s: float
    max_s: float
    first_result: Optional[Any]


async def run_execute_benchmark(
    spreadsheet_env: SpreadsheetEnv, code: str, num_runs: int = 10
) -> BenchmarkStats:
    durations = []
    results = []
    for i in range(num_runs):
        start = time.perf_counter()
        result = await spreadsheet_env.execute_command(code)
        elapsed = time.perf_counter() - start
        durations.append(elapsed)
        results.append(result)
        print(f"run {i + 1}/{num_runs}: {elapsed:.4f}s")

    avg = (sum(durations) / len(durations)) if durations else 0.0
    return BenchmarkStats(
        n=num_runs,
        avg_s=avg,
        min_s=min(durations) if durations else 0.0,
        max_s=max(durations) if durations else 0.0,
        first_result=results[0] if results else None,
    )


async def test_spreadsheet_env():
    user_query, file_uploads, initial_file_path = await get_task_definition("Task_3")
    spreadsheet_env = SpreadsheetEnv(
        user_query=user_query,
        file_uploads=file_uploads,
        initial_file_path=initial_file_path,
        task_id="Task_3",
    )
    success = await spreadsheet_env.setup(timeout_seconds=120)
    assert success

    code = """async function execute() {
        console.log("Hello, world!");
        return "Hello, world!";
    }
    """
    stats: BenchmarkStats = await run_execute_benchmark(
        spreadsheet_env, code, num_runs=10
    )
    if stats.first_result is not None:
        print(stats.first_result)
    print(f"benchmark: n={stats.n}, avg={stats.avg_s:.4f}s")
    print(f"min={stats.min_s:.4f}s, max={stats.max_s:.4f}s")
    # task_definition = await spreadsheet_env.get_task_definition()
    # print(task_definition)
    # result = await spreadsheet_env.teardown()
    # print(result)


if __name__ == "__main__":
    asyncio.run(test_spreadsheet_env())
