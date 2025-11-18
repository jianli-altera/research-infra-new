"""
Example usage of the benchmark SDK.

Usage:
    uv run python benchmarking/sdk/example.py
"""

import asyncio
import json
import logging
from datetime import datetime

from benchmarking.sdk import BenchmarkClient

# Configure logging
logging.basicConfig(level=logging.INFO)

# Initialize client
BENCHMARK_SERVICE_URL = (
    "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
)
AGENT_SERVER_URL = "https://staging-agent.fundamentalresearch.ai"
ENVIRONMENT_URL = "https://staging.shortcut.ai"
USERNAME = "tianhang"

with BenchmarkClient(
    base_url=BENCHMARK_SERVICE_URL,
    username=USERNAME,
    environment_url=ENVIRONMENT_URL,
) as client:
    # Start a benchmark with tags or task_ids
    result = client.start_benchmark(
        agent_server_url=AGENT_SERVER_URL,
        # tags=["unit_test"],
        task_ids=["type_1"],
        task_repeat_count=5,
    )
    run_id = result["benchmark_run_id"]
    print(f"Started benchmark: {run_id}")
    print(f"Spawned: {result['spawned']}, Failed: {result['failed']}")

    # View benchmark status in UI
    ui_url = (
        f"https://benchmark.shortcut.ai/?hours=12&view=tree&benchmark_run_id={run_id}"
    )
    print(f"View status: {ui_url}")

    # Poll for completion (with stall detection)
    print("Waiting for completion...")
    final_status = client.wait_for_completion(run_id)

    print(f"Status: {final_status['status']}")
    print(f"Score: {final_status.get('avg_programmatic_score', 'N/A')}")

    # Get detailed results for all tasks in parallel
    task_runs = final_status.get("task_runs", {})
    task_ids = list(task_runs.keys())

    print(f"\nFetching details for {len(task_ids)} tasks in parallel...")
    task_details = asyncio.run(
        client.get_all_task_details(
            run_id,
            task_ids,
            include_trace=False,
            include_verifications=True,
            max_concurrent=10,
        )
    )

    # Build results structure
    all_results = {
        "benchmark_run_id": run_id,
        "status": final_status["status"],
        "avg_programmatic_score": final_status.get("avg_programmatic_score"),
        "tasks": task_details,
    }

    # Print summary for each task
    for task_id, detail in task_details.items():
        print(f"\nTask {task_id}:")
        print(f"  Status: {task_runs[task_id].get('status', 'unknown')}")
        print(f"  Execution summary: {task_runs[task_id].get('execution_summary', {})}")

    # Save results to JSON file
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = f"benchmark_results_{run_id}_{timestamp}.json"
    with open(output_file, "w") as f:
        json.dump(all_results, f, indent=2)
    print(f"\nResults saved to: {output_file}")
