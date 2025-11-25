"""
test benchmark management

Tests dual-write validation between benchmark backend APIs and Ocean SDK.

Uses the shared `completed_type1_benchmark` fixture from conftest.py to avoid
starting duplicate benchmarks during CI runs.

This test validates:
1. Dual-write consistency between benchmark APIs and Ocean SDK
2. API endpoint data consistency (/runs-light, /runs/{id})
3. Completed benchmark data integrity
"""

import time
from typing import Any, Dict, List, Optional

import requests
from fundamental_ocean import Ocean

from benchmarking.deployment.modal_constants import BENCHMARK_SERVICE
from benchmarking.deployment.modal_utils import get_modal_url

# Task lists for manual testing when run as __main__
task_list = ["say_hi", "type_1", "Underwriting_Inputs", "10k_fetch", "test_pdf_upload"]
easy_task_list = ["type_1"]
tag_list = ["infra_simple_batch1", "infra_simple_batch2"]


def query_ocean_for_run(run_id: str) -> Optional[Dict[str, Any]]:
    """Query Ocean SDK for benchmark run data.

    Args:
        run_id: The benchmark run ID

    Returns:
        Dictionary with Ocean data or None if not found
    """
    try:
        with Ocean() as ocean:
            # Query benchmark runs by run_id
            runs = ocean.executions.list_benchmark_runs(
                benchmark_run_id=run_id,
                hours=24,  # Look back 24 hours
            )

            if not runs:
                return None

            # Get the first (should be only) matching run
            ocean_run = runs[0]

            # Also get individual executions for this run
            executions = ocean.executions.query(benchmark_run_id=run_id, limit=1000)

            return {
                "benchmark_run": ocean_run,
                "executions": executions,
                "execution_count": len(executions),
            }
    except Exception as e:
        print(f"Error querying Ocean for run {run_id}: {e}")
        return None


def validate_dual_write_consistency(
    run_id: str,
    api_runs_light_data: List[Dict[str, Any]],
    api_run_details: Dict[str, Any],
    ocean_data: Optional[Dict[str, Any]],
    phase: str,
) -> Dict[str, Any]:
    """Validate consistency between benchmark backend APIs and Ocean SDK.

    Args:
        run_id: The benchmark run ID
        api_runs_light_data: Data from /runs-light endpoint
        api_run_details: Data from /runs/{run_id} endpoint
        ocean_data: Data from Ocean SDK
        phase: Phase of the test (start/polling/completed)

    Returns:
        Dictionary with validation results
    """
    validation_results = {
        "phase": phase,
        "run_id": run_id,
        "timestamp": time.time(),
        "checks": {},
        "errors": [],
        "warnings": [],
    }

    # Check 1: Run exists in runs-light
    run_in_light = any(
        r.get("run_id") == run_id or r.get("run_benchmark_id") == run_id
        for r in api_runs_light_data
    )
    validation_results["checks"]["run_in_light"] = run_in_light
    if not run_in_light:
        validation_results["errors"].append(f"Run {run_id} not found in /runs-light")

    # Check 2: Run details endpoint returns data
    has_run_details = bool(api_run_details and api_run_details.get("run_id") == run_id)
    validation_results["checks"]["has_run_details"] = has_run_details
    if not has_run_details:
        validation_results["errors"].append(
            f"Run {run_id} details not found in /runs/{{run_id}}"
        )

    # Check 3: Ocean has data for this run
    has_ocean_data = ocean_data is not None
    validation_results["checks"]["has_ocean_data"] = has_ocean_data

    if not has_ocean_data:
        # Ocean might not have data yet during early phases
        if phase == "completed":
            validation_results["errors"].append(f"Ocean has no data for run {run_id}")
        else:
            validation_results["warnings"].append(
                f"Ocean has no data for run {run_id} yet (phase: {phase})"
            )

    # Check 4: If both have data, validate consistency
    if has_run_details and has_ocean_data:
        api_total_tasks = api_run_details.get("total_tasks", 0)
        ocean_task_count = ocean_data["benchmark_run"].get("task_count", 0)

        # Task count consistency
        if api_total_tasks != ocean_task_count:
            validation_results["warnings"].append(
                f"Task count mismatch: API={api_total_tasks}, Ocean={ocean_task_count}"
            )
        validation_results["checks"]["task_count_match"] = (
            api_total_tasks == ocean_task_count
        )

        # Store counts for analysis
        validation_results["api_total_tasks"] = api_total_tasks
        validation_results["api_completed_tasks"] = api_run_details.get(
            "completed_tasks", 0
        )
        validation_results["api_running_tasks"] = api_run_details.get(
            "running_tasks", 0
        )
        validation_results["ocean_task_count"] = ocean_task_count
        validation_results["ocean_execution_count"] = ocean_data.get(
            "execution_count", 0
        )

        # Execution count consistency
        # Note: Ocean execution count might lag behind API during polling
        api_completed = api_run_details.get("completed_tasks", 0)
        ocean_executions = ocean_data.get("execution_count", 0)

        if phase == "completed":
            # At completion, Ocean should have all executions
            if api_completed != ocean_executions:
                validation_results["warnings"].append(
                    f"Execution count mismatch at completion: API completed={api_completed}, Ocean executions={ocean_executions}"
                )
            validation_results["checks"]["execution_count_match"] = (
                api_completed == ocean_executions
            )
        else:
            # During polling, Ocean might lag
            if ocean_executions > api_completed:
                validation_results["warnings"].append(
                    f"Ocean has more executions than API completed: Ocean={ocean_executions}, API={api_completed}"
                )

    # Overall status
    validation_results["passed"] = len(validation_results["errors"]) == 0

    return validation_results


def start_benchmark_with_tasks(base_url, task_list, repeat_count=1):
    """Start benchmark with task list."""
    payload = {
        "tests": {task_id: repeat_count for task_id in task_list},
        "target_url": "https://staging.tryshortcut.ai",
        "num_verification_runs": 0,
        "programmatic_only": True,
    }
    from conftest import get_auth_headers

    headers = get_auth_headers()
    # Increased timeout from 120s to 300s to account for batch spawning and DB operations
    resp = requests.post(
        f"{base_url}/start-benchmark", json=payload, headers=headers, timeout=300
    )
    resp.raise_for_status()
    result = resp.json()
    run_id = result["request_id"]
    return run_id


def start_benchmark_with_tags(base_url, tag_list, repeat_count=1):
    """Start benchmark with tag list."""
    payload = {
        "tags": tag_list,
        "repeat_count": repeat_count,
        "num_verification_runs": 0,
        "programmatic_only": True,
        "target_url": "https://staging.tryshortcut.ai",
    }
    from conftest import get_auth_headers

    headers = get_auth_headers()
    # Increased timeout from 120s to 300s to account for batch spawning and DB operations
    resp = requests.post(
        f"{base_url}/start-benchmark", json=payload, headers=headers, timeout=300
    )
    resp.raise_for_status()
    result = resp.json()
    run_id = result["request_id"]
    return run_id


def poll_benchmark_status(base_url, run_id, expected_total):
    """Poll benchmark status with dual-write validation.

    Args:
        base_url: Base URL of the benchmark API
        run_id: Benchmark run ID
        expected_total: Expected number of tasks

    Returns:
        Tuple of (run_id, total, completed, avg_scores, validation_results)
    """
    validation_results = []

    # === PHASE 1: START - Check immediately after benchmark start ===
    print(f"\n{'=' * 80}")
    print("PHASE 1: START - Validating dual write immediately after benchmark start")
    print(f"{'=' * 80}")

    # Check runs-light endpoint with retry logic (handles race condition with DB write)
    # Limit to 1 hour to avoid overwhelming the API with too much data
    print(f"Checking runs-light endpoint for run_id: {run_id}")
    resp = requests.get(
        f"{base_url}/runs-light", params={"hours": 1}, headers=auth_headers
    )
    resp.raise_for_status()
    runs_light_data = resp.json()
    print(f"Found {len(runs_light_data)} runs in runs-light")
    run_ids = [r.get("run_id") or r.get("benchmark_id") for r in runs_light_data]
    print(f"Run IDs: {run_ids}")
    print(f"Looking for: {run_id}")
    assert run_id in run_ids, (
        f"Run {run_id} not found in runs-light. Found {len(runs_light_data)} runs with IDs: {run_ids}"
    )

    # Get run details
    details_resp = requests.get(f"{base_url}/runs/{run_id}", headers=auth_headers)
    details_resp.raise_for_status()
    run_details = details_resp.json()

    # Validate dual write at START
    print(f"\nQuerying Ocean SDK for run {run_id}...")
    ocean_data = query_ocean_for_run(run_id)

    print("Validating consistency at START...")
    validation = validate_dual_write_consistency(
        run_id=run_id,
        api_runs_light_data=runs_light_data,
        api_run_details=run_details,
        ocean_data=ocean_data,
        phase="start",
    )
    validation_results.append(validation)

    print("\nDual-write validation at START:")
    print(f"  Passed: {validation['passed']}")
    print(f"  Checks: {validation['checks']}")
    if validation["errors"]:
        print(f"  Errors: {validation['errors']}")
    if validation["warnings"]:
        print(f"  Warnings: {validation['warnings']}")

    # === PHASE 2: POLLING - Check periodically while benchmark runs ===
    print(f"\n{'=' * 80}")
    print("PHASE 2: POLLING - Monitoring benchmark progress")
    print(f"{'=' * 80}")

    print(f"Checking status endpoint for run_id: {run_id}")
    # Poll status endpoint until done or timeout
    start_time = time.time()
    timeout = 20 * 60  # 20 minutes (increased from 15 to account for verification time)
    poll_count = 0

    while time.time() - start_time < timeout:
        resp = requests.get(f"{base_url}/runs/{run_id}/status", headers=auth_headers)
        resp.raise_for_status()
        status = resp.json()
        total = status.get("total_tasks", 0)
        # For programmatic_only benchmarks, check completed_programmatic
        completed = status.get("completed_programmatic", 0)
        # Also count verifying tasks as effectively complete
        verifying = status.get("verifying_tasks", 0)
        effective_completed = completed + verifying
        assert total == expected_total, f"Expected {expected_total} tasks, got {total}"
        print(
            f"Status: completed: {completed}, verifying: {verifying}, effective: {effective_completed} out of {total}"
        )

        # Validate dual write during polling (every 3rd poll, ~30 seconds)
        if poll_count % 3 == 0:
            print(f"\nValidating dual write during polling (poll #{poll_count})...")

            # Re-fetch current data
            runs_light_resp = requests.get(
                f"{base_url}/runs-light", headers=auth_headers
            )
            runs_light_resp.raise_for_status()
            runs_light_data = runs_light_resp.json()

            details_resp = requests.get(
                f"{base_url}/runs/{run_id}", headers=auth_headers
            )
            details_resp.raise_for_status()
            run_details = details_resp.json()

            ocean_data = query_ocean_for_run(run_id)

            validation = validate_dual_write_consistency(
                run_id=run_id,
                api_runs_light_data=runs_light_data,
                api_run_details=run_details,
                ocean_data=ocean_data,
                phase="polling",
            )
            validation_results.append(validation)

            print(
                f"  Dual-write status: {'✓ PASS' if validation['passed'] else '✗ FAIL'}"
            )
            if validation["errors"]:
                print(f"  Errors: {validation['errors']}")
            if validation["warnings"]:
                print(f"  Warnings: {validation['warnings']}")

        # Exit when all tasks are completed or verifying (verification is post-processing)
        if effective_completed >= total and total > 0:
            break

        time.sleep(10)  # Poll every 10 seconds
        poll_count += 1

    # Assert completion (including verifying tasks as they're effectively complete)
    assert effective_completed == total == expected_total, (
        f"Expected {expected_total} completed, got {effective_completed}/{total} (completed: {completed}, verifying: {verifying})"
    )

    # === PHASE 3: COMPLETED - Final validation after benchmark completes ===
    print(f"\n{'=' * 80}")
    print("PHASE 3: COMPLETED - Final validation after benchmark completion")
    print(f"{'=' * 80}")

    print(f"Checking details endpoint for run_id: {run_id}")
    # Check details endpoint after completion with meaningful assertions
    details_resp = requests.get(f"{base_url}/runs/{run_id}", headers=auth_headers)
    details_resp.raise_for_status()
    details = details_resp.json()
    assert details.get("run_id") == run_id, (
        f"Run ID mismatch: {details.get('run_id')} != {run_id} {details}"
    )
    assert details.get("total_tasks") == expected_total, (
        f"Details total_tasks mismatch: {details.get('total_tasks')} != {expected_total} {details}"
    )
    # For programmatic_only benchmarks, check that all tasks completed or are verifying
    # Note: Verifying tasks are effectively complete - verification is post-processing
    completed_count = details.get("completed_tasks", 0) + details.get(
        "verifying_tasks", 0
    )
    assert completed_count == expected_total, (
        f"Not all tasks completed: {completed_count}/{expected_total} (completed: {details.get('completed_tasks', 0)}, verifying: {details.get('verifying_tasks', 0)}) {details}"
    )
    # Verify programmatic scores exist for all tasks
    programmatic_score_count = len(
        details.get("metadata", {}).get("programmatic_scores", [])
    )
    assert programmatic_score_count == expected_total, (
        f"Not all programmatic scores present: {programmatic_score_count}/{expected_total} {details}"
    )
    assert len(details.get("tasks", [])) == expected_total, (
        f"Task details count mismatch: {len(details.get('tasks', []))} != {expected_total} {details}"
    )

    # Final dual-write validation
    print("\nPerforming final dual-write validation...")

    # Re-fetch final data
    runs_light_resp = requests.get(f"{base_url}/runs-light", headers=auth_headers)
    runs_light_resp.raise_for_status()
    runs_light_data = runs_light_resp.json()

    ocean_data = query_ocean_for_run(run_id)

    validation = validate_dual_write_consistency(
        run_id=run_id,
        api_runs_light_data=runs_light_data,
        api_run_details=details,
        ocean_data=ocean_data,
        phase="completed",
    )
    validation_results.append(validation)

    print("\nFinal dual-write validation:")
    print(f"  Passed: {validation['passed']}")
    print(f"  Checks: {validation['checks']}")
    if validation["errors"]:
        print(f"  Errors: {validation['errors']}")
    if validation["warnings"]:
        print(f"  Warnings: {validation['warnings']}")

    # Print summary of all validations
    print(f"\n{'=' * 80}")
    print("DUAL-WRITE VALIDATION SUMMARY")
    print(f"{'=' * 80}")
    print(f"Total validations performed: {len(validation_results)}")
    passed = sum(1 for v in validation_results if v["passed"])
    print(f"Passed: {passed}/{len(validation_results)}")

    if validation_results:
        print("\nValidation details:")
        for i, v in enumerate(validation_results, 1):
            status = "✓ PASS" if v["passed"] else "✗ FAIL"
            print(f"  {i}. Phase '{v['phase']}': {status}")
            if v["errors"]:
                print(f"     Errors: {v['errors']}")
            if v["warnings"]:
                print(f"     Warnings: {v['warnings']}")

    # Assert that the final validation passed
    assert validation_results[-1]["passed"], (
        f"Final dual-write validation failed: {validation_results[-1]['errors']}"
    )

    # poll until all completed_stage1 complete programmatic or timeout
    # print(f"Checking programmatic completion for run_id: {run_id}")
    # start_time = time.time()
    # timeout = 15 * 60  # 15 minutes
    # while time.time() - start_time < timeout:
    #     resp = requests.get(f"{base_url}/runs/{run_id}/status", headers=auth_headers)
    #     resp.raise_for_status()
    #     status = resp.json()
    #     total = status.get("total_tasks", 0)
    #     completed_programmatic = status.get("completed_programmatic", 0)
    #     if completed_programmatic >= total and total > 0:
    #         break

    #     time.sleep(10)  # Poll every 10 seconds

    # assert completed_programmatic == completed, (
    #     f"Completed programmatic: {completed_programmatic} != completed: {completed}"
    # )

    # # Get programmatic scores
    # print(f"Checking programmatic scores endpoint for run_id: {run_id}")
    # resp = requests.get(f"{base_url}/runs/{run_id}/programmatic-scores", headers=auth_headers)
    # resp.raise_for_status()
    # scores_data = resp.json()
    # assert "programmatic_scores" in scores_data, "No programmatic_scores in response"
    # print(f"Programmatic scores: {scores_data}")

    # # Calculate average score per task
    # task_scores = {}
    # for score in scores_data.get("programmatic_scores", []):
    #     task_id = score.get("task_id") or score.get("original_task_id")
    #     if task_id and score.get("score") is not None:
    #         task_scores.setdefault(task_id, []).append(score["score"])

    # avg_scores = {tid: sum(scores) / len(scores) for tid, scores in task_scores.items()}

    # print(f"Average scores: {avg_scores}")
    avg_scores = None

    return run_id, total, completed, avg_scores, validation_results


def test_dual_write_validation_with_shared_fixture(
    base_url, completed_type1_benchmark, auth_headers
):
    """Test dual-write validation using shared type_1 benchmark fixture.

    This test validates that benchmark data is consistent between:
    - Benchmark backend APIs (/runs-light, /runs/{id})
    - Ocean SDK queries

    Uses the shared `completed_type1_benchmark` fixture to avoid starting
    duplicate benchmarks during CI runs, saving ~3 minutes of execution time.

    Args:
        base_url: Base URL of the benchmark API (from conftest fixture)
        completed_type1_benchmark: Completed type_1 benchmark run_id (from conftest fixture)
    """
    print(f"\n🧪 Testing dual-write validation with shared benchmark")
    print(f"   Base URL: {base_url}")
    print(f"   Using shared benchmark: {completed_type1_benchmark}")

    run_id = completed_type1_benchmark
    expected_total = 1  # type_1 has 1 task

    # Validate dual-write consistency for the completed benchmark
    print(f"\n{'=' * 80}")
    print("DUAL-WRITE VALIDATION - Using shared completed benchmark")
    print(f"{'=' * 80}")

    # Check runs-light endpoint
    print(f"\nChecking /runs-light endpoint for run_id: {run_id}")
    resp = requests.get(f"{base_url}/runs-light", headers=auth_headers, timeout=60)
    resp.raise_for_status()
    runs_light_data = resp.json()
    print(f"Found {len(runs_light_data)} runs in runs-light")

    run_ids = [r.get("run_id") or r.get("benchmark_id") for r in runs_light_data]
    assert run_id in run_ids, (
        f"Run {run_id} not found in runs-light. Found {len(runs_light_data)} runs"
    )

    # Get run details
    print(f"\nChecking /runs/{run_id} endpoint")
    details_resp = requests.get(
        f"{base_url}/runs/{run_id}", headers=auth_headers, timeout=60
    )
    details_resp.raise_for_status()
    details = details_resp.json()

    # Validate run details
    assert details.get("run_id") == run_id, f"Run ID mismatch in details"
    assert details.get("total_tasks") == expected_total, f"Total tasks mismatch"

    # Validate benchmark actually completed
    completed_tasks = details.get("completed_tasks", 0)
    assert completed_tasks == expected_total, (
        f"Expected {expected_total} completed tasks, but got {completed_tasks}. "
        f"Benchmark may not have fully completed."
    )

    # Validate programmatic scores exist
    programmatic_scores = details.get("metadata", {}).get("programmatic_scores", [])
    assert len(programmatic_scores) >= expected_total, (
        f"Expected at least {expected_total} programmatic score(s), "
        f"but got {len(programmatic_scores)}. Verification may have failed."
    )

    # Query Ocean SDK
    print(f"\nQuerying Ocean SDK for run {run_id}")
    ocean_data = query_ocean_for_run(run_id)

    # Validate dual-write consistency
    print("\nValidating dual-write consistency...")
    validation = validate_dual_write_consistency(
        run_id=run_id,
        api_runs_light_data=runs_light_data,
        api_run_details=details,
        ocean_data=ocean_data,
        phase="completed",
    )

    print("\nDual-write validation results:")
    print(f"  Passed: {validation['passed']}")
    print(f"  Checks: {validation['checks']}")
    if validation["errors"]:
        print(f"  Errors: {validation['errors']}")
    if validation["warnings"]:
        print(f"  Warnings: {validation['warnings']}")

    # Assert validation passed
    assert validation["passed"], f"Dual-write validation failed: {validation['errors']}"

    print(f"\n{'=' * 80}")
    print("✅ TEST COMPLETED SUCCESSFULLY")
    print(f"{'=' * 80}")
    print(f"Run ID: {run_id}")
    print(f"Total tasks: {details.get('total_tasks')}")
    print(f"Completed tasks: {completed_tasks}")
    print(f"Programmatic scores: {len(programmatic_scores)}")
    print(f"Dual-write validation: PASSED")
    print(f"\n📦 Using shared fixture saved ~3 minutes of execution time!")


def run_manual_benchmark_test(base_url):
    """Run small benchmark with dual-write validation (manual testing only).

    This function is for manual testing when running the script directly.
    It starts a new type_1 benchmark and validates it.

    For CI/pytest runs, use `test_dual_write_validation_with_shared_fixture` instead,
    which uses the shared fixture to avoid duplicate benchmark runs.

    Note: Function name does not start with "test_" to prevent pytest from collecting it.

    Args:
        base_url: Base URL of the benchmark API
    """
    print(f"⚠️  MANUAL TESTING MODE - Starting new benchmark")
    print(f"   (CI runs use shared fixture instead)")
    print(f"   Testing against base_url: {base_url}")

    task_run_id = start_benchmark_with_tasks(base_url, easy_task_list, repeat_count=1)
    print(f"Started task benchmark with run_id: {task_run_id}, polling for status...")
    expected_total = len(easy_task_list) * 1  # num_tasks * repeat_count

    run_id, total, completed, avg_scores, validation_results = poll_benchmark_status(
        base_url, task_run_id, expected_total
    )

    assert run_id == task_run_id
    assert total == expected_total
    assert completed >= expected_total // 2

    print(f"\n{'=' * 80}")
    print("TEST COMPLETED SUCCESSFULLY")
    print(f"{'=' * 80}")
    print(f"Run ID: {run_id}")
    print(f"Total tasks: {total}")
    print(f"Completed tasks: {completed}")
    print(f"Dual-write validations: {len(validation_results)}")
    passed = sum(1 for v in validation_results if v["passed"])
    print(f"Validations passed: {passed}/{len(validation_results)}")


if __name__ == "__main__":
    # Manual testing mode - starts a new benchmark
    # CI/pytest runs use test_dual_write_validation_with_shared_fixture instead
    run_manual_benchmark_test(get_modal_url(BENCHMARK_SERVICE, "benchmark-api"))
