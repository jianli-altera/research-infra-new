"""
Run a single task using the benchmark service.

uv run python benchmarking/service/examples/run_benchmarks_example.py
"""

import requests

from benchmarking.deployment.modal_constants import BENCHMARK_SERVICE
from benchmarking.deployment.modal_utils import get_modal_url

# Use the new endpoint with correct URL pattern
URL = f"{get_modal_url(BENCHMARK_SERVICE, 'benchmark-api')}/benchmark-runs"


def start_benchmark_run(task_id: str, auth_token: str = None):
    """Run a single task using the benchmark service."""

    # Request payload - using the correct structure for StartBenchmarkRunByTaskIdsRequest
    payload = {
        "task_runs": {
            task_id: {
                "task_id": task_id,
                "task_repeat_count": 1,
                "verifier_repeat_counts_per_task_repeat": {"accuracy_verification": 1},
            }
        },
        "model": "claude-3-5-sonnet-20241022",
        "agent_server_url": "https://longcut-xkfx.onrender.com",
        "api_url": "https://staging.tryshortcut.ai",
        "bypass_rate_limit": False,
    }

    # Headers
    headers = {}
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"

    # Make request
    response = requests.post(URL, json=payload, headers=headers)

    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")

    return response.json()


if __name__ == "__main__":
    # Example usage
    task_id = "type_1"  # Replace with actual task ID
    auth_token = "test-benchmark-runs"  # Replace with actual token

    result = start_benchmark_run(task_id, auth_token)

    if "benchmark_run_id" in result:
        print(f"\n✅ Benchmark run started: {result['benchmark_run_id']}")
        print(f"📊 Total runs: {result.get('total_runs', 0)}")
        print(f"✅ Spawned tasks: {result.get('spawned', [])}")
        if result.get("failed"):
            print(f"❌ Failed tasks: {result['failed']}")
    else:
        print(f"❌ Error: {result.get('error', 'Unknown error')}")
