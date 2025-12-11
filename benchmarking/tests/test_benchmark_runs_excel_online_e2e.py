"""
End-to-end integration test for /v1/benchmark-runs endpoint with Excel Online environment.

This test verifies the complete benchmark workflow using ONLY the v1 REST API
with the Excel Online environment (environment_type="excel"):
1. Start benchmark using POST /v1/benchmark-runs
2. Wait for completion using GET /v1/benchmark-runs/{id}
3. Retrieve task execution details using GET /v1/benchmark-runs/{id}/{task_id}
4. Verify programmatic score is saved and equals 10.0

This test does NOT use Ocean SDK, so it can run in CI without database access.
"""

import os
import time

import pytest
import requests


def test_benchmark_runs_endpoint_excel_online_e2e(base_url, auth_headers):
    """
    End-to-end test for /v1/benchmark-runs endpoint with Excel Online environment.

    This test:
    1. Starts a type_1 benchmark using the v1 /benchmark-runs endpoint with environment_type="excel"
    2. Waits for completion using the v1 API (not Ocean SDK)
    3. Retrieves run details and task executions from the v1 API
    4. Validates programmatic score equals 10.0 (perfect match for type_1)

    Requires TEST_BASE_URL environment variable to be set (no default).
    """
    # Require explicit TEST_BASE_URL - no default value
    if not os.environ.get("TEST_BASE_URL"):
        pytest.skip(
            "TEST_BASE_URL environment variable must be explicitly set for this test"
        )

    print("\n🧪 Testing /v1/benchmark-runs endpoint e2e with Excel Online environment")

    # Step 1: Start benchmark using v1 endpoint with Excel Online environment
    print(
        "\n🚀 Step 1: Starting benchmark with POST /v1/benchmark-runs (Excel Online)..."
    )

    task_id = "type_1"

    # Payload using the new task_runs structure with Excel Online environment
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
        "api_url": "https://staging.plugin.shortcut.ai",
        "bypass_rate_limit": False,
        "environment_type": "excel",  # Use Excel Online environment
    }

    response = requests.post(
        f"{base_url}/v1/benchmark-runs",
        json=payload,
        headers=auth_headers,
        timeout=90,
    )

    assert response.status_code == 201, f"Failed to start benchmark: {response.text}"

    result = response.json()
    benchmark_run_id = result["benchmark_run_id"]

    print(f"   ✅ Started benchmark: {benchmark_run_id}")
    print(f"   📊 Total runs: {result.get('total_runs', 0)}")
    print(f"   ✅ Spawned tasks: {result.get('spawned', [])}")
    print("   🌐 Environment: Excel Online")

    # Validate response structure
    assert "benchmark_run_id" in result
    assert result.get("total_runs") > 0
    assert len(result.get("spawned", [])) > 0

    # Step 2: Wait for completion using v1 API
    # Excel Online benchmarks may take longer due to browser automation
    print(
        "\n⏳ Step 2: Waiting for completion via GET /v1/benchmark-runs/{id} (max 15 minutes)..."
    )

    start_time = time.time()
    timeout = 15 * 60  # 15 minutes (longer timeout for Excel Online)
    poll_interval = 10  # Poll every 10 seconds
    completed = False

    while time.time() - start_time < timeout:
        try:
            status_response = requests.get(
                f"{base_url}/v1/benchmark-runs/{benchmark_run_id}",
                headers=auth_headers,
                timeout=30,
            )

            if status_response.status_code == 200:
                run_data = status_response.json()
                status = run_data.get("status")
                elapsed = int(time.time() - start_time)

                # Get execution summary for progress info
                exec_summary = run_data.get("execution_summary", {})
                completed_count = exec_summary.get("completed", 0)
                total_count = exec_summary.get("total", 0)

                print(
                    f"   [{elapsed}s] Status: {status} "
                    f"(executions: {completed_count}/{total_count} completed)"
                )

                # Check if benchmark is completed
                if status == "completed":
                    completed = True
                    print(f"\n   ✅ Benchmark completed in {elapsed}s")
                    break
                elif status in ["cancelled", "failed"]:
                    raise AssertionError(f"Benchmark ended with status: {status}")
            else:
                print(f"   ⚠️  Status check returned {status_response.status_code}")

        except AssertionError:
            raise
        except Exception as e:
            print(f"   ⚠️  Status check failed: {e}")

        time.sleep(poll_interval)

    # Assert completion
    assert completed, f"Benchmark did not complete within {timeout}s"

    # Step 3: Get detailed run information from v1 API
    print(
        "\n📊 Step 3: Retrieving benchmark details from GET /v1/benchmark-runs/{id}..."
    )

    detail_response = requests.get(
        f"{base_url}/v1/benchmark-runs/{benchmark_run_id}",
        headers=auth_headers,
        timeout=30,
    )

    assert detail_response.status_code == 200, (
        f"Failed to get benchmark details: {detail_response.text}"
    )

    run_detail = detail_response.json()

    print(f"   Run ID: {run_detail.get('benchmark_run_id')}")
    print(f"   Status: {run_detail.get('status')}")
    print(f"   Model: {run_detail.get('model')}")
    print(f"   Avg Programmatic Score: {run_detail.get('avg_programmatic_score')}")

    # Validate benchmark run
    assert run_detail.get("benchmark_run_id") == benchmark_run_id
    assert run_detail.get("status") == "completed"

    # Check task_runs contains our task
    task_runs = run_detail.get("task_runs", {})
    assert task_id in task_runs, f"Task {task_id} not found in task_runs"

    # Step 4: Get task execution details with verifications
    print(
        f"\n🔍 Step 4: Getting task execution details from GET /v1/benchmark-runs/{{id}}/{task_id}..."
    )

    task_response = requests.get(
        f"{base_url}/v1/benchmark-runs/{benchmark_run_id}/{task_id}",
        params={"include_verifications": True},
        headers=auth_headers,
        timeout=30,
    )

    assert task_response.status_code == 200, (
        f"Failed to get task details: {task_response.text}"
    )

    task_detail = task_response.json()

    print(f"   Task ID: {task_detail.get('task_id')}")
    print(f"   Execution count: {len(task_detail.get('executions', []))}")

    executions = task_detail.get("executions", [])
    assert len(executions) >= 1, (
        f"Expected at least 1 execution, found {len(executions)}"
    )

    execution = executions[0]
    print(f"   Execution ID: {execution.get('execution_id')}")
    print(f"   Execution Status: {execution.get('status')}")

    # Step 5: Verify programmatic score
    print("\n🎯 Step 5: Checking programmatic verification score...")

    # Track whether we verified at least one score
    score_verified = False

    # Check avg_programmatic_score at run level
    avg_score = run_detail.get("avg_programmatic_score")
    if avg_score is not None:
        print(f"   Run-level avg_programmatic_score: {avg_score}")
        assert avg_score == 10.0, (
            f"Expected avg_programmatic_score of 10.0 for type_1, but got {avg_score}"
        )
        print("   ✅ Run-level programmatic score verified: 10.0")
        score_verified = True

    # Check score_stats_by_type
    score_stats = run_detail.get("score_stats_by_type", {})
    if score_stats:
        print(f"   Score stats by type: {score_stats}")
        # Find accuracy_verification stats
        for verif_type, stats in score_stats.items():
            if "accuracy" in verif_type.lower():
                assert stats.get("avg") == 10.0, (
                    f"Expected avg score of 10.0 for {verif_type}, got {stats.get('avg')}"
                )
                print(f"   ✅ {verif_type} avg score verified: 10.0")
                score_verified = True

    # Check verifications at execution level
    verifications = execution.get("verifications", [])
    if verifications:
        print(f"   Found {len(verifications)} verification(s) on execution")

        for verification in verifications:
            verif_type = verification.get("type", "")
            score = verification.get("score")
            print(f"      - {verif_type}: score={score}")

            if "accuracy_verification" in verif_type:
                assert score == 10.0, (
                    f"Expected accuracy_verification score of 10.0, got {score}"
                )
                print("   ✅ Execution-level verification score verified: 10.0")
                score_verified = True
    else:
        print("   ⚠️  No verifications found on execution (may still be processing)")

    # MANDATORY: Ensure we actually verified at least one score
    assert score_verified, (
        "No programmatic score was verified! "
        f"avg_programmatic_score={avg_score}, "
        f"score_stats_by_type={score_stats}, "
        f"verifications={verifications}"
    )

    print(
        "\n🎉 All tests passed! /v1/benchmark-runs endpoint e2e workflow with Excel Online verified successfully."
    )


if __name__ == "__main__":
    # Can run directly for manual testing
    # Requires TEST_BASE_URL environment variable to be set (no default)
    base_url = os.environ.get("TEST_BASE_URL")

    if not base_url:
        print("❌ Error: TEST_BASE_URL environment variable must be set")
        print("\nUsage:")
        print(
            "  TEST_BASE_URL=https://your-api.modal.run python test_benchmark_runs_excel_online_e2e.py"
        )
        print("    python benchmarking/tests/test_benchmark_runs_excel_online_e2e.py")
        exit(1)

    print(f"Testing against: {base_url}")

    # For manual testing, create empty auth headers
    from conftest import get_auth_headers

    test_benchmark_runs_endpoint_excel_online_e2e(base_url, get_auth_headers())
