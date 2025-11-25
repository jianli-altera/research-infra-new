"""
test task management

1. create task with
- task id = random uuid
- tag = "infra_test"
- initial file = benchmark_ui/tests/data/empty_file.xlsx
- user query = "type 1 in sheet 1 cell A1"

2. get task by task id
- check all fields

3. get "infra_test" tasks by tag
- verify new task exists
- check all fields

4. edit task
- edit user query to "type 2 in sheet 1 cell A1"

5. get task
- check all fields

6. delete task

7. get "infra_test" tasks by tag
- verify task is deleted
"""

import uuid

import pytest
import requests

TEST_TAG = "infra_test"


@pytest.fixture
def task_id():
    """Generate a unique task ID for testing."""
    return f"test_{uuid.uuid4().hex[:8]}"


def test_task_management(base_url, empty_file_path, task_id, auth_headers):
    """Test complete task management CRUD flow."""

    # 1. Create task
    with open(empty_file_path, "rb") as f:
        files = {
            "initial_file": (
                "empty_file.xlsx",
                f,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        }
        data = {
            "task_id": task_id,
            "user_query": "type 1 in sheet 1 cell A1",
            "tags": [TEST_TAG],
        }
        resp = requests.post(
            f"{base_url}/create-test", files=files, data=data, headers=auth_headers
        )
        resp.raise_for_status()
        assert resp.status_code == 200, resp.text

    # 2. Get task by task id - check all fields
    resp = requests.get(f"{base_url}/tests/{task_id}", headers=auth_headers)
    resp.raise_for_status()
    task = resp.json()
    assert task["task_id"] == task_id
    assert task["user_query"] == "type 1 in sheet 1 cell A1"
    assert TEST_TAG in task.get("tags", [])

    # 3. Get "infra_test" tasks by tag - verify new task exists
    resp = requests.get(
        f"{base_url}/benchmark/tasks", params={"tags": [TEST_TAG]}, headers=auth_headers
    )
    resp.raise_for_status()
    tasks = resp.json().get("tests", [])
    task_ids = [t["task_id"] for t in tasks]
    assert task_id in task_ids, f"Couldn't find new test in {tasks}"

    # Check all fields for the task
    found_task = next(t for t in tasks if t["task_id"] == task_id)
    assert found_task["user_query"] == "type 1 in sheet 1 cell A1"
    assert TEST_TAG in found_task.get("tags", [])

    # 4. Edit task - edit user query to "type 2 in sheet 1 cell A1"
    data = {"user_query": "type 2 in sheet 1 cell A1"}
    resp = requests.put(
        f"{base_url}/update-test/{task_id}", data=data, headers=auth_headers
    )
    resp.raise_for_status()

    # 5. Get task - check all fields
    resp = requests.get(f"{base_url}/tests/{task_id}", headers=auth_headers)
    resp.raise_for_status()
    task = resp.json()
    assert task["task_id"] == task_id
    assert task["user_query"] == "type 2 in sheet 1 cell A1"
    assert TEST_TAG in task.get("tags", [])

    # 6. Delete task
    resp = requests.delete(f"{base_url}/delete-test/{task_id}", headers=auth_headers)
    resp.raise_for_status()

    # 7. Get "infra_test" tasks by tag - verify task is deleted
    resp = requests.get(
        f"{base_url}/benchmark/tasks", params={"tags": [TEST_TAG]}, headers=auth_headers
    )
    resp.raise_for_status()
    tasks = resp.json()
    task_ids = [t["task_id"] for t in tasks.get("tasks", [])]
    assert task_id not in task_ids
