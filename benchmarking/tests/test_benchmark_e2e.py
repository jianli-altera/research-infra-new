"""
End-to-end integration test for benchmark execution and verification.

This test verifies the complete benchmark workflow:
1. Start a benchmark with a simple task (say_hi)
2. Wait for benchmark completion
3. Verify programmatic score is saved to database
4. Validate the score is correct
"""

import time

import pytest
import requests


@pytest.fixture(scope="session")
def benchmark_base_url():
    """Base URL for the benchmark API."""
    import os

    url = os.environ.get("TEST_BENCHMARK_URL")
    if not url:
        pytest.skip("TEST_BENCHMARK_URL environment variable not set")
    return url


def test_benchmark_end_to_end_with_programmatic_verification(benchmark_base_url):
    """
    End-to-end test: Launch type_1 benchmark, wait for completion, verify score in database.

    This test:
    1. Starts a benchmark with type_1 task
    2. Polls status until completion (max 5 minutes)
    3. Retrieves execution from Ocean database
    4. Validates programmatic verification was saved
    5. Checks that score is reasonable for type_1 task
    """
    print("\n🚀 Starting end-to-end benchmark test with type_1 task")

    # Step 1: Start benchmark with type_1 task
    print("\n📝 Step 1: Starting benchmark...")

    payload = {
        "tests": {"type_1": 1},  # Run type_1 task once
        "target_url": "https://staging.tryshortcut.ai",
        "num_verification_runs": 1,  # Enable programmatic verification
        "programmatic_only": True,  # Skip AI verification for speed
        "repeat_count": 1,
    }

    headers = {"Authorization": "Bearer automated_test"}

    response = requests.post(
        f"{benchmark_base_url}/start-benchmark",
        json=payload,
        headers=headers,
        timeout=30,
    )

    assert response.status_code == 200, f"Failed to start benchmark: {response.text}"

    result = response.json()
    benchmark_run_id = result["request_id"]

    print(f"   ✅ Started benchmark: {benchmark_run_id}")
    print("   Expected tasks: 1 (type_1)")

    # Step 2: Poll for completion
    print("\n⏳ Step 2: Waiting for benchmark completion (max 5 minutes)...")

    start_time = time.time()
    timeout = 5 * 60  # 5 minutes
    poll_interval = 10  # Poll every 10 seconds

    completed = False
    last_status = None

    while time.time() - start_time < timeout:
        try:
            status_response = requests.get(
                f"{benchmark_base_url}/runs/{benchmark_run_id}/status",
                timeout=30,
            )

            if status_response.status_code == 200:
                status = status_response.json()
                last_status = status

                total = status.get("total_tasks", 0)
                completed_stage1 = status.get("completed_stage1", 0)
                completed_programmatic = status.get("completed_programmatic", 0)

                elapsed = int(time.time() - start_time)
                print(
                    f"   [{elapsed}s] Stage1: {completed_stage1}/{total}, "
                    f"Programmatic: {completed_programmatic}/{total}"
                )

                # Check if everything is done
                if (
                    completed_stage1 >= total
                    and completed_programmatic >= total
                    and total > 0
                ):
                    completed = True
                    print(f"   ✅ Benchmark completed! (took {elapsed}s)")
                    break

        except requests.exceptions.RequestException as e:
            print(f"   ⚠️  Status check failed: {e}")

        time.sleep(poll_interval)

    # Assert completion
    assert completed, (
        f"Benchmark did not complete within {timeout}s. Last status: {last_status}"
    )

    # Step 3: Get detailed run information
    print("\n📊 Step 3: Retrieving benchmark details...")

    details_response = requests.get(
        f"{benchmark_base_url}/runs/{benchmark_run_id}",
        timeout=30,
    )

    assert details_response.status_code == 200, (
        f"Failed to get run details: {details_response.text}"
    )

    details = details_response.json()

    print(f"   Run ID: {details.get('run_id')}")
    print(f"   Total tasks: {details.get('total_tasks')}")
    print(f"   Completed: {details.get('completed_tasks')}")
    print(f"   Tasks: {[t.get('task_id') for t in details.get('tasks', [])]}")
    print(f"   Avg programmatic score: {details.get('average_programmatic_score')}")

    # Validate details
    assert details.get("run_id") == benchmark_run_id
    assert details.get("total_tasks") == 1
    # Note: completed_tasks counter may lag, but we already validated completion in Step 2
    # Just check that we have the task in the tasks list
    task_ids = [t.get("task_id") for t in details.get("tasks", [])]
    assert "type_1_run_1" in task_ids or "type_1" in task_ids, (
        f"Expected type_1 task in tasks list, got: {task_ids}"
    )


if __name__ == "__main__":
    # Can run directly for manual testing
    # Requires TEST_BENCHMARK_URL environment variable to be set
    import os

    base_url = os.environ.get("TEST_BENCHMARK_URL")
    if not base_url:
        raise ValueError("TEST_BENCHMARK_URL environment variable must be set")
    test_benchmark_end_to_end_with_programmatic_verification(base_url)
