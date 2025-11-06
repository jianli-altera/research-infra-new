"""
End-to-end integration test for /v1/benchmark-runs endpoint.

This test verifies the complete benchmark workflow using the v1 REST API:
1. Start benchmark using /v1/benchmark-runs endpoint
2. Wait for completion using Ocean SDK (not status endpoint)
3. Retrieve benchmark details from Ocean
4. Verify programmatic score is saved and equals 10.0

This test uses the new task_runs structure and Ocean SDK for status tracking,
validating the dual-write functionality.
"""

import os
import time

import pytest
import requests
from fundamental_ocean import Ocean

# TODO: Re-enable in CI once /v1/benchmark-runs endpoint is stable
pytestmark = pytest.mark.skip_ci


def test_benchmark_runs_endpoint_e2e(base_url):
    """
    End-to-end test for /v1/benchmark-runs endpoint with programmatic verification.

    This test:
    1. Starts a type_1 benchmark using the v1 /benchmark-runs endpoint
    2. Waits for completion using Ocean SDK (not status endpoint)
    3. Retrieves run details from Ocean
    4. Validates programmatic score equals 10.0 (perfect match for type_1)

    Requires TEST_BASE_URL environment variable to be set (no default).
    """
    # Require explicit TEST_BASE_URL - no default value
    if not os.environ.get("TEST_BASE_URL"):
        pytest.skip(
            "TEST_BASE_URL environment variable must be explicitly set for this test"
        )

    print("\n🧪 Testing /v1/benchmark-runs endpoint e2e with programmatic verification")

    # Step 1: Start benchmark using v1 endpoint
    print("\n🚀 Step 1: Starting benchmark with /v1/benchmark-runs endpoint...")

    task_id = "type_1"

    # Payload using the new task_runs structure from run_benchmarks_example.py
    payload = {
        "task_runs": {
            task_id: {
                "task_id": task_id,
                "task_repeat_count": 1,
                "verifier_repeat_counts_per_task_repeat": {
                    "accuracy_verification": 1
                },  # Programmatic verification
            }
        },
        "model": "claude-3-5-sonnet-20241022",
        "agent_server_url": "https://longcut-xkfx.onrender.com",
        "api_url": "https://staging.tryshortcut.ai",
        "bypass_rate_limit": False,
    }

    headers = {"Authorization": "Bearer test-benchmark-runs-e2e"}

    response = requests.post(
        f"{base_url}/v1/benchmark-runs",
        json=payload,
        headers=headers,
        timeout=90,
    )

    assert response.status_code == 201, f"Failed to start benchmark: {response.text}"

    result = response.json()
    benchmark_run_id = result["benchmark_run_id"]

    print(f"   ✅ Started benchmark: {benchmark_run_id}")
    print(f"   📊 Total runs: {result.get('total_runs', 0)}")
    print(f"   ✅ Spawned tasks: {result.get('spawned', [])}")

    # Validate response structure
    assert "benchmark_run_id" in result
    assert result.get("total_runs") > 0
    assert len(result.get("spawned", [])) > 0

    # Step 2: Wait for completion using Ocean SDK (not status endpoint)
    print("\n⏳ Step 2: Waiting for completion via Ocean SDK (max 15 minutes)...")

    start_time = time.time()
    timeout = 15 * 60  # 15 minutes
    poll_interval = 10  # Poll every 10 seconds
    completed = False
    ocean_data = None

    while time.time() - start_time < timeout:
        try:
            with Ocean() as ocean:
                # Query for executions in this benchmark run
                executions = ocean.executions.query(
                    benchmark_run_id=benchmark_run_id, limit=1000
                )

                if not executions:
                    elapsed = int(time.time() - start_time)
                    print(
                        f"   [{elapsed}s] No executions found yet in Ocean for {benchmark_run_id}"
                    )
                    time.sleep(poll_interval)
                    continue

                # Check execution statuses
                completed_count = 0
                verifying_count = 0
                running_count = 0
                failed_count = 0

                for execution in executions:
                    status = execution.status
                    if status == "COMPLETED":
                        completed_count += 1
                    elif status == "VERIFYING":
                        verifying_count += 1
                    elif status in ["RUNNING", "PENDING"]:
                        running_count += 1
                    elif status in ["FAILED", "VERIFICATION_FAILED"]:
                        failed_count += 1

                total_executions = len(executions)
                elapsed = int(time.time() - start_time)

                print(
                    f"   [{elapsed}s] Ocean status: {completed_count}/{total_executions} completed, "
                    f"{verifying_count} verifying, {running_count} running, {failed_count} failed"
                )

                # Check if all executions are completed
                if completed_count >= 1 and completed_count == total_executions:
                    # Verify that executions have verifications attached
                    has_verification = False
                    for execution in executions:
                        if execution.verifications and len(execution.verifications) > 0:
                            has_verification = True
                            print(
                                f"   ✅ Found {len(execution.verifications)} verification(s) on execution {execution.execution_id}"
                            )
                            break

                    if has_verification:
                        completed = True
                        ocean_data = executions
                        print(f"\n   ✅ Benchmark completed in {elapsed}s")
                        break
                    else:
                        print(
                            "   ⚠️  Executions completed but no verifications found yet"
                        )

        except Exception as e:
            print(f"   ⚠️  Ocean query failed: {e}")

        time.sleep(poll_interval)

    # Assert completion
    assert completed, f"Benchmark did not complete within {timeout}s via Ocean SDK"
    assert ocean_data is not None, "Ocean data should be available after completion"

    # Step 3: Get detailed run information from Ocean
    print("\n📊 Step 3: Retrieving benchmark details from Ocean SDK...")

    with Ocean() as ocean:
        # Get benchmark run details
        benchmark_runs = ocean.executions.list_benchmark_runs(
            benchmark_run_id=benchmark_run_id, hours=24
        )

        assert (
            len(benchmark_runs) > 0
        ), f"Benchmark run {benchmark_run_id} not found in Ocean"

        benchmark_run = benchmark_runs[0]

        print(f"   Run ID: {benchmark_run.benchmark_run_id}")
        print(f"   Task count: {benchmark_run.task_count}")
        print(f"   Status: {benchmark_run.status}")
        print(f"   Metadata: {benchmark_run.metadata}")

        # Validate benchmark run
        assert benchmark_run.benchmark_run_id == benchmark_run_id
        assert benchmark_run.task_count == 1

        # Get executions for detailed validation
        executions = ocean.executions.query(
            benchmark_run_id=benchmark_run_id, limit=1000
        )

        assert len(executions) == 1, f"Expected 1 execution, found {len(executions)}"

        execution = executions[0]

        print(f"   Execution ID: {execution.execution_id}")
        print(f"   Task ID: {execution.task_id}")
        print(f"   Status: {execution.status}")

        assert (
            execution.task_id == task_id
        ), f"Expected task_id '{task_id}', got '{execution.task_id}'"

    # Step 4: Verify programmatic score from Ocean verifications
    print("\n🔍 Step 4: Verifying programmatic score from Ocean SDK...")

    with Ocean() as ocean:
        # Get the execution with verifications
        execution = ocean.executions.get(execution_id=execution.execution_id)

        assert execution is not None, f"Execution {execution.execution_id} not found"
        assert (
            execution.verifications is not None
        ), f"No verifications found for execution {execution.execution_id}"

        verifications = execution.verifications
        assert (
            len(verifications) > 0
        ), f"No verifications found for {task_id}. Execution: {execution}"

        print(f"   Found {len(verifications)} verification(s)")

        # Find programmatic verification
        programmatic_verification = None
        for verification in verifications:
            if (
                "accuracy_verification" in verification.type
                or "programmatic" in verification.type.lower()
            ):
                programmatic_verification = verification
                break

        assert (
            programmatic_verification is not None
        ), f"No programmatic verification found. Verifications: {[v.type for v in verifications]}"

        score_value = programmatic_verification.score

        print(f"   Verification ID: {programmatic_verification.verification_id}")
        print(f"   Verification type: {programmatic_verification.type}")
        print(f"   Programmatic score: {score_value}")
        print(f"   Verification metadata: {programmatic_verification.metadata}")

        # Assert that the score is 10.0 (perfect match for type_1 task)
        assert (
            score_value == 10.0
        ), f"Expected programmatic score of 10.0 for type_1, but got {score_value}"

        print("   ✅ Programmatic score verified: 10.0 (perfect match)")

        # Additional validation: Check that verification is properly linked
        assert programmatic_verification.task_id == task_id, (
            f"Verification task_id mismatch: expected '{task_id}', "
            f"got '{programmatic_verification.task_id}'"
        )
        assert programmatic_verification.benchmark_run_id == benchmark_run_id, (
            f"Verification run_id mismatch: expected '{benchmark_run_id}', "
            f"got '{programmatic_verification.benchmark_run_id}'"
        )

        print("   ✅ Verification properly linked to benchmark run and task")

    print(
        "\n🎉 All tests passed! /v1/benchmark-runs endpoint e2e workflow verified successfully."
    )


if __name__ == "__main__":
    # Can run directly for manual testing
    # Requires TEST_BASE_URL environment variable to be set (no default)
    base_url = os.environ.get("TEST_BASE_URL")

    if not base_url:
        print("❌ Error: TEST_BASE_URL environment variable must be set")
        print("\nUsage:")
        print(
            "  TEST_BASE_URL=https://your-api.modal.run python test_benchmark_runs_e2e.py"
        )
        print("    python benchmarking/tests/test_benchmark_runs_e2e.py")
        exit(1)

    print(f"Testing against: {base_url}")
    test_benchmark_runs_endpoint_e2e(base_url)
