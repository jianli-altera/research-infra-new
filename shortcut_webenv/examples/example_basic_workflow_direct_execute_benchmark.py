#!/usr/bin/env python3
"""
SpreadJS Service Direct Execute Workflow Benchmark

Runs the direct-execute workflow test case N times.
Measures total time and code-execution timing (/execute_code).

NOTE: This requires a modern frontend that supports direct code execution.
"""

import asyncio
import sys
import time

import httpx


async def run_single_iteration(
    client: httpx.AsyncClient, base_url: str, session_id: str, iteration: int
):
    """Run a single iteration of the direct execute workflow.

    Returns the measured code execution elapsed time in seconds.
    """

    # 1. Start a session
    await client.post(
        f"{base_url}/sessions",
        json={
            "session_id": session_id,
            "init_file_url": "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx",
            "api_url": "https://staging.shortcut.ai",
            "agent_url": "https://staging-agent.fundamentalresearch.ai",
            "record_video": False,
        },
    )

    # 2. Direct execute code to set cell D1 to 1
    url = f"{base_url}/sessions/{session_id}/execute_code"
    exec_start = time.time()
    response = await client.post(
        url,
        json={
            "code": """
            async function execute(): Promise<void> {
                const sheet = workbook.getActiveSheet();
                sheet.setCell("D1", 1);
            }"""
        },
    )
    exec_elapsed = time.time() - exec_start

    # If frontend doesn't support direct execution, surface error
    if response.status_code != 200:
        try:
            detail = response.json().get("detail", response.text)
        except Exception:
            detail = response.text
        raise RuntimeError(
            f"Direct execute failed (status {response.status_code}): {detail}"
        )

    # 3. Stop the session
    await client.delete(
        f"{base_url}/sessions/{session_id}",
    )

    return exec_elapsed


async def check_server(base_url: str) -> bool:
    """Check if the service is running."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(f"{base_url}/health")
            return response.status_code == 200
    except Exception:
        return False


async def run_benchmark(iterations: int = 10):
    """Run benchmark for specified iterations."""
    print("=" * 60)
    print("SpreadJS Direct Execute Workflow Benchmark")
    print("=" * 60)

    # base_url = "https://k8txakyzoh81t0.r463.modal.host"
    base_url = (
        "https://fairies-dev--feitongyang-spreadsheet-session-api.modal.run"
        # "http://localhost:8000"
    )

    # Check if server is running
    print(f"\nChecking if server is running at {base_url}...")
    if not await check_server(base_url):
        print("\n❌ ERROR: Service is not running!")
        print(f"\nPlease start the service at {base_url}")
        return None

    print(f"✓ Server is running at {base_url}")
    print(f"\nRunning {iterations} iterations...\n")

    times = []
    exec_times = []

    async with httpx.AsyncClient(timeout=600.0) as client:
        for i in range(iterations):
            session_id = f"direct_exec_benchmark_session_{i}"

            start = time.time()
            try:
                exec_time = await run_single_iteration(
                    client, base_url, session_id, i + 1
                )
                elapsed = time.time() - start
                times.append(elapsed)
                exec_times.append(exec_time)
                print(
                    f"Iteration {i + 1:2d}: total {elapsed * 1000:7.2f}ms, execute {exec_time * 1000:7.2f}ms"
                )
            except Exception as e:
                print(f"Iteration {i + 1:2d}: FAILED - {e}")
                # Continue with remaining iterations

    if not times:
        print("\n❌ All iterations failed!")
        return None

    # Calculate statistics
    avg_time = sum(times) / len(times)
    min_time = min(times)
    max_time = max(times)
    exec_avg = sum(exec_times) / len(exec_times)
    exec_min = min(exec_times)
    exec_max = max(exec_times)

    print("\n" + "=" * 60)
    print("Results:")
    print("=" * 60)
    print(f"Successful iterations: {len(times)}/{iterations}")
    print(f"Average time: {avg_time * 1000:7.2f}ms")
    print(f"Min time:     {min_time * 1000:7.2f}ms")
    print(f"Max time:     {max_time * 1000:7.2f}ms")
    print(f"Total time:   {sum(times) * 1000:7.2f}ms")
    print("-" * 60)
    print("Code execute times:")
    print(f"Average exec: {exec_avg * 1000:7.2f}ms")
    print(f"Min exec:     {exec_min * 1000:7.2f}ms")
    print(f"Max exec:     {exec_max * 1000:7.2f}ms")
    print("=" * 60)

    return {
        "times": times,
        "avg": avg_time,
        "min": min_time,
        "max": max_time,
        "total": sum(times),
        "exec_times": exec_times,
        "exec_avg": exec_avg,
        "exec_min": exec_min,
        "exec_max": exec_max,
        "successful": len(times),
        "total_iterations": iterations,
    }


if __name__ == "__main__":
    print("Direct Execute SpreadJS Service Workflow Benchmark")
    print("=" * 60)
    result = asyncio.run(run_benchmark(iterations=10))
    if result is None:
        sys.exit(1)
    sys.exit(0)
