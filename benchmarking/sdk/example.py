"""Example usage of the benchmark SDK."""

import logging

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
    # Start a benchmark with tags
    result = client.start_benchmark(
        agent_server_url=AGENT_SERVER_URL,
        # tags=["unit_test"],
        task_ids={"type_1": 5},
        task_repeat_count=2,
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

    # Get detailed results for a specific task
    task_runs = final_status.get("task_runs", {})
    if task_runs:
        task_id = list(task_runs.keys())[0]
        detail = client.get_task_detail(
            run_id,
            task_id,
            include_trace=False,
            include_verifications=True,
        )

        print(f"\nTask {task_id}:")
        print(f"  Status: {task_runs[task_id].get('status', 'unknown')}")
        print(f"  Execution summary: {task_runs[task_id].get('execution_summary', {})}")
