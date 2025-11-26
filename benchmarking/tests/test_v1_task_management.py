"""
Test v1 task management CRUD operations with file uploads.

1. Create task with file upload
2. Try to create duplicate task_id - verify 409 rejection
3. Get task by task_id - verify all fields
4. Get tasks by tag - verify new task exists
5. Update task with new description
6. Get task - verify updates applied
7. Delete task (soft delete)
8. Get task - verify 404
9. Create same task_id again (tests inactive handling)
10. Get task - verify new ACTIVE task returned
11. Get all task versions - verify both ACTIVE and INACTIVE versions
12. Delete new task (cleanup)
"""

import json
import uuid

import pytest
import requests

TEST_TAG = "v1_infra_test"


@pytest.fixture
def task_id():
    """Generate a unique task ID for testing."""
    return f"v1_test_{uuid.uuid4().hex[:8]}"


def test_v1_task_management(base_url, empty_file_path, task_id, auth_headers):
    """Test complete v1 task management CRUD flow with file uploads."""

    # 1. Create task with file upload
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
            "description": "Initial description for v1 test",
            "tags": [TEST_TAG, "initial"],
            "source": "v1_test_suite",
            "metadata": json.dumps({"version": 1, "test": True}),
        }
        resp = requests.post(
            f"{base_url}/v1/tasks",
            files=files,
            data=data,
            headers=auth_headers,
            timeout=90,
        )
        assert resp.status_code == 201, f"Failed to create task: {resp.text}"
        created_task = resp.json()
        assert created_task["task_id"] == task_id
        assert created_task["status"] == "ACTIVE"
        task_uuid = created_task["uuid"]

    # 2. Try to create duplicate task_id - should fail with 409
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
            "description": "Duplicate task",
            "tags": [TEST_TAG],
            "source": "v1_test_suite",
        }
        resp = requests.post(
            f"{base_url}/v1/tasks",
            files=files,
            data=data,
            headers=auth_headers,
            timeout=90,
        )
        assert resp.status_code == 409, f"Should reject duplicate task_id: {resp.text}"
        assert "already exists" in resp.json()["error"].lower()

    # 3. Get task by task_id - check all fields
    resp = requests.get(
        f"{base_url}/v1/tasks/{task_id}",
        headers=auth_headers,
        timeout=90,
    )
    assert resp.status_code == 200
    task = resp.json()
    assert task["task_id"] == task_id
    assert task["uuid"] == task_uuid
    assert task["description"] == "Initial description for v1 test"
    assert set(task["tags"]) == {TEST_TAG, "initial"}
    assert task["source"] == "v1_test_suite"
    assert task["metadata"]["version"] == 1

    # 4. Get tasks by tag - verify new task exists
    resp = requests.get(
        f"{base_url}/v1/tasks",
        params={"tags": [TEST_TAG], "page": 1, "page_size": 100},
        headers=auth_headers,
        timeout=90,
    )
    assert resp.status_code == 200, f"Failed to list tasks: {resp.text}"
    tasks = resp.json()["tasks"]
    task_ids = [t["task_id"] for t in tasks]
    assert task_id in task_ids, f"Couldn't find new task in {task_ids}"

    # 5. Update task - change description, tags, and files
    with (
        open(empty_file_path, "rb") as initial_f,
        open(empty_file_path, "rb") as golden_f,
    ):
        files = {
            "initial_file": (
                "updated_initial.xlsx",
                initial_f,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
            "golden_file": (
                "updated_golden.xlsx",
                golden_f,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
        }
        data = {
            "description": "Updated description for v1 test",
            "tags": [TEST_TAG, "updated"],
        }
        resp = requests.patch(
            f"{base_url}/v1/tasks/{task_id}",
            files=files,
            data=data,
            headers=auth_headers,
            timeout=90,
        )
        assert resp.status_code == 200, f"Failed to update task: {resp.text}"

    # 6. Get task - verify all updates applied including new files
    resp = requests.get(
        f"{base_url}/v1/tasks/{task_id}",
        headers=auth_headers,
        timeout=90,
    )
    assert resp.status_code == 200
    updated_task = resp.json()
    assert updated_task["task_id"] == task_id
    assert updated_task["uuid"] == task_uuid  # UUID should not change
    assert updated_task["description"] == "Updated description for v1 test"
    assert set(updated_task["tags"]) == {TEST_TAG, "updated"}
    # Verify files were updated
    assert any("updated_initial.xlsx" in f for f in updated_task["initial_files"]), (
        "Initial file should be updated"
    )
    assert any("updated_golden.xlsx" in f for f in updated_task["golden_files"]), (
        "Golden file should be updated"
    )

    # 7. Delete task (soft delete)
    resp = requests.delete(
        f"{base_url}/v1/tasks/{task_id}",
        headers=auth_headers,
        timeout=90,
    )
    assert resp.status_code == 204

    # 8. Get task - verify 404 (soft deleted)
    resp = requests.get(
        f"{base_url}/v1/tasks/{task_id}",
        headers=auth_headers,
        timeout=90,
    )
    assert resp.status_code == 404, "Deleted task should return 404"

    # 9. Create same task_id again (tests inactive handling)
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
            "description": "Recreated task after delete",
            "tags": [TEST_TAG, "recreated"],
            "source": "v1_test_suite",
        }
        resp = requests.post(
            f"{base_url}/v1/tasks",
            files=files,
            data=data,
            headers=auth_headers,
            timeout=90,
        )
        assert resp.status_code == 201, f"Failed to recreate task: {resp.text}"
        recreated_task = resp.json()
        assert recreated_task["task_id"] == task_id
        assert recreated_task["status"] == "ACTIVE"
        # New UUID should be different from old one
        assert recreated_task["uuid"] != task_uuid

    # 10. Get task - verify new ACTIVE task returned
    resp = requests.get(
        f"{base_url}/v1/tasks/{task_id}",
        headers=auth_headers,
        timeout=90,
    )
    assert resp.status_code == 200
    task = resp.json()
    assert task["task_id"] == task_id
    assert task["description"] == "Recreated task after delete"
    assert task["status"] == "ACTIVE"

    # 11. Get all task versions - verify both ACTIVE and INACTIVE versions
    resp = requests.get(
        f"{base_url}/v1/tasks/{task_id}/all",
        headers=auth_headers,
        timeout=90,
    )
    assert resp.status_code == 200
    all_tasks = resp.json()
    assert isinstance(all_tasks, list), "/all should return a list"
    assert len(all_tasks) == 2, (
        f"Expected 2 tasks (1 ACTIVE, 1 INACTIVE), got {len(all_tasks)}"
    )

    # Check that we have one of each status
    statuses = [t["status"] for t in all_tasks]
    assert "ACTIVE" in statuses
    assert "INACTIVE" in statuses

    # 12. Delete new task (cleanup)
    resp = requests.delete(
        f"{base_url}/v1/tasks/{task_id}",
        headers=auth_headers,
        timeout=90,
    )
    assert resp.status_code == 204
