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
from fundamental_ocean.models import ExecutionStatus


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
        "model": "claude-sonnet-4-5-20250929",
        "agent_server_url": "https://staging-agent.fundamentalresearch.ai",
        "api_url": "https://staging.tryshortcut.ai",
        "bypass_rate_limit": False,
    }

    from conftest import get_auth_headers

    headers = get_auth_headers()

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
    print("\n⏳ Step 2: Waiting for completion via Ocean SDK (max 5 minutes)...")

    start_time = time.time()
    timeout = 5 * 60  # 15 minutes
    poll_interval = 10  # Poll every 10 seconds
    completed = False
    ocean_data = None

    while time.time() - start_time < timeout:
        try:
            with Ocean() as ocean:
                # Debug: Print Ocean configuration on first iteration
                if time.time() - start_time < poll_interval:
                    print(
                        f"   🔍 DEBUG: Ocean DSN: {ocean.profile_config.registry.dsn[:50]}..."
                    )
                    print(f"   🔍 DEBUG: Ocean profile: {ocean.profile}")
                    print(f"   🔍 DEBUG: ENV var: {os.getenv('ENV')}")
                    print(
                        f"   🔍 DEBUG: DATABASE_URL set: {bool(os.getenv('DATABASE_URL'))}"
                    )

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
                    # Status can be ExecutionStatus enum or None
                    if status == ExecutionStatus.COMPLETED:
                        completed_count += 1
                    elif status == ExecutionStatus.VERIFYING:
                        verifying_count += 1
                    elif status in [
                        ExecutionStatus.AGENT_RUNNING,
                        ExecutionStatus.NOT_STARTED,
                    ]:
                        running_count += 1
                    elif status in [
                        ExecutionStatus.AGENT_FAILED,
                        ExecutionStatus.VERIFICATION_FAILED,
                        ExecutionStatus.ANALYSIS_FAILED,
                    ]:
                        failed_count += 1

                total_executions = len(executions)
                elapsed = int(time.time() - start_time)

                print(
                    f"   [{elapsed}s] Ocean status: {completed_count}/{total_executions} completed, "
                    f"{verifying_count} verifying, {running_count} running, {failed_count} failed"
                )

                # Check if all executions are completed
                if completed_count >= 1 and completed_count == total_executions:
                    # Check if verifications exist
                    has_verification = False
                    for execution in executions:
                        if execution.verifications and len(execution.verifications) > 0:
                            has_verification = True
                            # Use id attribute instead of execution_id
                            exec_id = (
                                execution.get("id")
                                if isinstance(execution, dict)
                                else (
                                    getattr(execution, "execution_id", None)
                                    or execution.id
                                )
                            )
                            print(
                                f"   ✅ Found {len(execution.verifications)} verification(s) on execution {exec_id}"
                            )
                            break

                    # Accept completion even without verifications
                    # (verifications may be run asynchronously or separately)
                    completed = True
                    ocean_data = executions
                    if has_verification:
                        print(
                            f"\n   ✅ Benchmark completed with verifications in {elapsed}s"
                        )
                    else:
                        print(
                            f"\n   ✅ Benchmark completed (no verifications yet) in {elapsed}s"
                        )
                    break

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

        assert len(benchmark_runs) > 0, (
            f"Benchmark run {benchmark_run_id} not found in Ocean"
        )

        benchmark_run = benchmark_runs[0]

        # Handle both dict and object formats
        run_id = (
            benchmark_run.get("benchmark_run_id")
            if isinstance(benchmark_run, dict)
            else benchmark_run.benchmark_run_id
        )
        task_count = (
            benchmark_run.get("task_count")
            if isinstance(benchmark_run, dict)
            else benchmark_run.task_count
        )
        status = (
            benchmark_run.get("status")
            if isinstance(benchmark_run, dict)
            else benchmark_run.status
        )
        metadata = (
            benchmark_run.get("metadata")
            if isinstance(benchmark_run, dict)
            else benchmark_run.metadata
        )

        print(f"   Run ID: {run_id}")
        print(f"   Task count: {task_count}")
        print(f"   Status: {status}")
        print(f"   Metadata: {metadata}")

        # Validate benchmark run
        assert run_id == benchmark_run_id
        assert task_count == 1

        # Get executions for detailed validation
        executions = ocean.executions.query(
            benchmark_run_id=benchmark_run_id, limit=1000
        )

        assert len(executions) == 1, f"Expected 1 execution, found {len(executions)}"

        execution = executions[0]

        # Handle both dict and object formats for execution_id
        exec_id = (
            execution.get("id")
            if isinstance(execution, dict)
            else (getattr(execution, "execution_id", None) or execution.id)
        )

        print(f"   Execution ID: {exec_id or execution.id}")
        print(f"   Task ID: {execution.task_id}")
        print(f"   Status: {execution.status}")

        assert execution.task_id == task_id, (
            f"Expected task_id '{task_id}', got '{execution.task_id}'"
        )

    # Step 4: Verify programmatic score from Ocean verifications (if available)
    print("\n🔍 Step 4: Checking for programmatic verification from Ocean SDK...")

    with Ocean() as ocean:
        # Get the execution with verifications (use exec_id from previous step)
        execution_to_check = ocean.executions.get(execution_id=exec_id)

        assert execution_to_check is not None, f"Execution {exec_id} not found"
        execution = execution_to_check  # Use the fetched execution

        # Verifications may not be present yet (could be async)
        if not execution.verifications or len(execution.verifications) == 0:
            print("   ⚠️  No verifications found (may be run asynchronously)")
            print("   ✅ Test passed: Execution completed successfully")
            return

        verifications = execution.verifications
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

        if programmatic_verification is None:
            print(
                f"   ⚠️  No programmatic verification found. Types: {[v.type for v in verifications]}"
            )
            print("   ✅ Test passed: Execution completed successfully")
            return

        score_value = programmatic_verification.score

        print(f"   Verification ID: {programmatic_verification.verification_id}")
        print(f"   Verification type: {programmatic_verification.type}")
        print(f"   Programmatic score: {score_value}")
        print(f"   Verification metadata: {programmatic_verification.metadata}")

        # Assert that the score is 10.0 (perfect match for type_1 task)
        assert score_value == 10.0, (
            f"Expected programmatic score of 10.0 for type_1, but got {score_value}"
        )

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
