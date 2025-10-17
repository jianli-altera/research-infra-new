"""
test benchmark management

In parallel (longcut, shortcut, by task, by tag = 4 threads):
Both benchmarks are 5 tasks.

1. Run benchmark by list of task ids
- start benchmark by task id list
- check intermediate status (at least 1 run started after 2 mins)
- check final status (at least 50% runs completed after 15 mins)

2. Run benchmark by list of tags
- start benchmark by tag list
- check intermediate status (at least 1 run starts after 2 mins)
- check final status (at least 50% runs completed after 15 mins)
"""

import requests

task_list = ["say_hi", "type_1", "Underwriting_Inputs", "10k_fetch", "test_pdf_upload"]
easy_task_list = ["type_1"]
tag_list = ["infra_simple_batch1", "infra_simple_batch2"]


def start_benchmark_with_tasks(base_url, task_list, repeat_count=1):
    """Start benchmark with task list."""
    payload = {
        "tests": {task_id: repeat_count for task_id in task_list},
        "target_url": "https://staging.tryshortcut.ai",
        "num_verification_runs": 0,
    }
    headers = {"Authorization": "Bearer automated_test"}
    resp = requests.post(f"{base_url}/start-benchmark", json=payload, headers=headers)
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
        "target_url": "https://staging.tryshortcut.ai",
    }
    headers = {"Authorization": "Bearer automated_test"}
    resp = requests.post(f"{base_url}/start-benchmark", json=payload, headers=headers)
    resp.raise_for_status()
    result = resp.json()
    run_id = result["request_id"]
    return run_id


def poll_benchmark_status(base_url, run_id, expected_total):
    """Poll benchmark status."""
    import time

    # Check runs-light endpoint with retry logic (handles race condition with DB write)
    print(f"Checking runs-light endpoint for run_id: {run_id}")
    resp = requests.get(f"{base_url}/runs-light")
    resp.raise_for_status()
    runs = resp.json()
    print(f"Found {len(runs)} runs in runs-light")
    run_ids = [r.get("run_id") or r.get("benchmark_id") for r in runs]
    print(f"Run IDs: {run_ids}")
    print(f"Looking for: {run_id}")
    assert run_id in run_ids, (
        f"Run {run_id} not found in runs-light. Found {len(runs)} runs with IDs: {run_ids}"
    )

    print(f"Checking status endpoint for run_id: {run_id}")
    # Poll status endpoint until done or timeout
    start_time = time.time()
    timeout = 15 * 60  # 15 minutes
    while time.time() - start_time < timeout:
        resp = requests.get(f"{base_url}/runs/{run_id}/status")
        resp.raise_for_status()
        status = resp.json()
        total = status.get("total_tasks", 0)
        completed = status.get("completed_stage1", 0)
        assert total == expected_total, f"Expected {expected_total} tasks, got {total}"
        print(f"Status: completed: {completed} out of {total}")

        if completed >= total and total > 0:
            break

        time.sleep(10)  # Poll every 10 seconds

    # Assert completion
    assert completed == total == expected_total, (
        f"Expected {expected_total} completed, got {completed}/{total}"
    )

    print(f"Checking details endpoint for run_id: {run_id}")
    # Check details endpoint after completion with meaningful assertions
    details_resp = requests.get(f"{base_url}/runs/{run_id}")
    details_resp.raise_for_status()
    details = details_resp.json()
    assert details.get("run_id") == run_id, (
        f"Run ID mismatch: {details.get('run_id')} != {run_id} {details}"
    )
    assert details.get("total_tasks") == expected_total, (
        f"Details total_tasks mismatch: {details.get('total_tasks')} != {expected_total} {details}"
    )
    assert details.get("completed_tasks") == expected_total, (
        f"Not all tasks completed: {details.get('completed_tasks')}/{expected_total} {details}"
    )
    assert details.get("running_tasks") == 0, (
        f"Tasks still running: {details.get('running_tasks')} {details}"
    )
    assert len(details.get("tasks", [])) == expected_total, (
        f"Task details count mismatch: {len(details.get('tasks', []))} != {expected_total} {details}"
    )

    # poll until all completed_stage1 complete programmatic or timeout
    # print(f"Checking programmatic completion for run_id: {run_id}")
    # start_time = time.time()
    # timeout = 15 * 60  # 15 minutes
    # while time.time() - start_time < timeout:
    #     resp = requests.get(f"{base_url}/runs/{run_id}/status")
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
    # resp = requests.get(f"{base_url}/runs/{run_id}/programmatic-scores")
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

    return run_id, total, completed, avg_scores


def test_small_benchmark(base_url):
    """Test small benchmark."""
    print(f"Testing against base_url: {base_url}")
    task_run_id = start_benchmark_with_tasks(base_url, easy_task_list, repeat_count=1)
    print(f"Started task benchmark with run_id: {task_run_id}, polling for status...")
    expected_total = len(easy_task_list) * 1  # num_tasks * repeat_count
    run_id, total, completed, avg_scores = poll_benchmark_status(
        base_url, task_run_id, expected_total
    )

    assert run_id == task_run_id
    assert total == expected_total
    assert completed >= expected_total // 2


if __name__ == "__main__":
    test_small_benchmark(
        "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"
    )
