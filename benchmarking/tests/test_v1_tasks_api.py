"""
End-to-end tests for v1 tasks API endpoints.

Tests the superset of functionality:
- GET /v1/tasks with pagination and multiple tag filtering (AND/OR)
- GET /v1/tasks/{taskId} with Ocean consistency validation
- GET /v1/tasks/tags for retrieving all unique tags
"""

import pytest
import requests
from fundamental_ocean import Ocean


class TestV1TasksAPI:
    """Comprehensive tests for v1 tasks endpoints."""

    def test_tasks_list_with_pagination_and_filters(self, base_url, auth_headers):
        """
        Test listing tasks with pagination and tag filtering (superset test).

        Covers:
        - Basic listing
        - Pagination
        - Single and multiple tag filtering with AND/OR operators
        """
        print("\n🧪 Testing GET /v1/tasks (list, pagination, and filters)")

        # 1. Basic listing with pagination
        response = requests.get(
            f"{base_url}/v1/tasks",
            params={"page": 1, "page_size": 10},
            headers=auth_headers,
            timeout=90,
        )

        assert response.status_code == 200, f"Failed to list tasks: {response.text}"
        data = response.json()

        # Verify pagination structure (total omitted for performance)
        assert all(k in data for k in ["tasks", "page", "page_size", "has_more"])
        assert data["page"] == 1
        assert data["page_size"] == 10
        assert len(data["tasks"]) <= 10

        print(f"   ✅ Listed {len(data['tasks'])} tasks with pagination")

        # 2. Find tasks with tags for filtering tests
        if len(data["tasks"]) == 0:
            pytest.skip("No tasks available for testing")

        # Find a tag to test with
        test_tag = None
        test_tags_multi = None
        for task in data["tasks"]:
            if task.get("tags"):
                if not test_tag:
                    test_tag = task["tags"][0]
                if len(task["tags"]) >= 2:
                    test_tags_multi = task["tags"][:2]

        # 3. Test single tag filtering (if available)
        if test_tag:
            response = requests.get(
                f"{base_url}/v1/tasks",
                params={"tags": [test_tag], "page": 1, "page_size": 20},
                headers=auth_headers,
                timeout=90,
            )

            assert response.status_code == 200
            filtered = response.json()

            # Verify all tasks have the tag
            for task in filtered["tasks"]:
                assert test_tag in task.get("tags", [])

            print(
                f"   ✅ Single tag filter works: '{test_tag}' ({len(filtered['tasks'])} tasks)"
            )

        # 4. Test multiple tags with OR operator (if available)
        if test_tags_multi:
            response = requests.get(
                f"{base_url}/v1/tasks",
                params={
                    "tags": test_tags_multi,
                    "tag_operator": "OR",
                    "page": 1,
                    "page_size": 20,
                },
                headers=auth_headers,
                timeout=90,
            )

            assert response.status_code == 200
            or_filtered = response.json()

            # Verify tasks have at least one of the tags
            for task in or_filtered["tasks"]:
                task_tags = set(task.get("tags", []))
                assert len(task_tags & set(test_tags_multi)) > 0

            print(
                f"   ✅ OR filter works: {test_tags_multi} ({len(or_filtered['tasks'])} tasks)"
            )

            # 5. Test multiple tags with AND operator
            response = requests.get(
                f"{base_url}/v1/tasks",
                params={
                    "tags": test_tags_multi,
                    "tag_operator": "AND",
                    "page": 1,
                    "page_size": 20,
                },
                headers=auth_headers,
                timeout=90,
            )

            assert response.status_code == 200
            and_filtered = response.json()

            # Verify tasks have all tags
            for task in and_filtered["tasks"]:
                task_tags = set(task.get("tags", []))
                assert set(test_tags_multi).issubset(task_tags)

            print(
                f"   ✅ AND filter works: {test_tags_multi} ({len(and_filtered['tasks'])} tasks)"
            )

        # 6. Test invalid operator validation
        response = requests.get(
            f"{base_url}/v1/tasks",
            params={"tags": ["test"], "tag_operator": "INVALID"},
            headers=auth_headers,
            timeout=90,
        )

        assert response.status_code == 400
        print("   ✅ Invalid operator rejected (400)")

    def test_tasks_get_by_id_with_ocean_consistency(self, base_url, auth_headers):
        """
        Test getting task by ID and verify Ocean consistency (superset test).

        Covers:
        - Get specific task
        - Response structure validation
        - Ocean SDK consistency check
        - 404 handling
        """
        print("\n🧪 Testing GET /v1/tasks/{taskId}")

        # Get a task ID from list
        list_response = requests.get(
            f"{base_url}/v1/tasks",
            params={"page": 1, "page_size": 1},
            headers=auth_headers,
            timeout=90,
        )

        assert list_response.status_code == 200
        tasks = list_response.json()["tasks"]

        if len(tasks) == 0:
            pytest.skip("No tasks available")

        test_task_id = tasks[0]["task_id"]
        print(f"   Testing with task ID: {test_task_id}")

        # 1. Get task by ID
        response = requests.get(
            f"{base_url}/v1/tasks/{test_task_id}",
            headers=auth_headers,
            timeout=90,
        )

        assert response.status_code == 200
        task = response.json()

        # Verify structure
        required_fields = [
            "task_id",
            "description",
            "tags",
            "initial_files",
            "reference_data_files",
        ]
        for field in required_fields:
            assert field in task

        assert task["task_id"] == test_task_id
        print(f"   ✅ Retrieved task with all required fields")

        # 2. Verify consistency with Ocean SDK
        with Ocean() as ocean:
            ocean_task = ocean.tasks.get(test_task_id)

        assert ocean_task is not None
        assert ocean_task.task_id == test_task_id

        # Compare key fields
        assert task["description"] == ocean_task.description
        assert set(task.get("tags", [])) == set(ocean_task.tags or [])

        print("   ✅ Data matches Ocean SDK")

        # 3. Test 404 for non-existent task
        response = requests.get(
            f"{base_url}/v1/tasks/nonexistent_task_999",
            headers=auth_headers,
            timeout=90,
        )

        assert response.status_code == 404
        print("   ✅ Returns 404 for non-existent task")

    def test_tasks_tags_endpoint(self, base_url, auth_headers):
        """
        Test GET /v1/tasks/tags endpoint (superset test).

        Covers:
        - List all unique tags
        - Verify sorting and deduplication
        - Verify tags can be used for filtering
        """
        print("\n🧪 Testing GET /v1/tasks/tags")

        # 1. Get all tags
        response = requests.get(
            f"{base_url}/v1/tasks/tags",
            headers=auth_headers,
            timeout=90,
        )

        assert response.status_code == 200
        tags = response.json()

        assert isinstance(tags, list)
        print(f"   ✅ Retrieved {len(tags)} unique tags")

        # 2. Verify sorting and no duplicates
        if len(tags) > 1:
            assert tags == sorted(tags), "Tags should be sorted"
            print("   ✅ Tags are sorted")

        assert len(tags) == len(set(tags)), "Tags should be unique"
        print("   ✅ No duplicates")

        # 3. Verify tags can be used for filtering
        if len(tags) > 0:
            test_tag = tags[0]

            # Use the tag to filter tasks
            response = requests.get(
                f"{base_url}/v1/tasks",
                params={"tags": [test_tag], "page": 1, "page_size": 10},
                headers=auth_headers,
                timeout=90,
            )

            assert response.status_code == 200
            filtered_tasks = response.json()["tasks"]

            # Verify results have the tag
            for task in filtered_tasks:
                assert test_tag in task.get("tags", [])

            print(
                f"   ✅ Tag '{test_tag}' can be used for filtering ({len(filtered_tasks)} tasks)"
            )

    def test_pagination_edge_cases(self, base_url, auth_headers):
        """
        Test pagination edge cases.

        Covers:
        - Invalid page numbers
        - Invalid page sizes
        - Page navigation
        """
        print("\n🧪 Testing pagination edge cases")

        # 1. Invalid page number (< 1)
        response = requests.get(
            f"{base_url}/v1/tasks",
            params={"page": 0, "page_size": 10},
            headers=auth_headers,
            timeout=90,
        )

        assert response.status_code in [400, 422], "Should reject page=0"
        print("   ✅ Rejects page=0")

        # 2. Invalid page size (> 100)
        response = requests.get(
            f"{base_url}/v1/tasks",
            params={"page": 1, "page_size": 101},
            headers=auth_headers,
            timeout=90,
        )

        assert response.status_code in [400, 422], "Should reject page_size > 100"
        print("   ✅ Rejects page_size > 100")

        # 3. Test has_more flag accuracy
        response = requests.get(
            f"{base_url}/v1/tasks",
            params={"page": 1, "page_size": 5},
            headers=auth_headers,
            timeout=90,
        )

        assert response.status_code == 200
        data = response.json()

        if data["has_more"]:
            # Verify page 2 exists
            response2 = requests.get(
                f"{base_url}/v1/tasks",
                params={"page": 2, "page_size": 5},
                headers=auth_headers,
                timeout=90,
            )

            assert response2.status_code == 200
            data2 = response2.json()
            assert len(data2["tasks"]) > 0, "has_more=true but page 2 is empty"

            print("   ✅ has_more flag is accurate")


if __name__ == "__main__":
    # Run tests directly for manual testing
    import os

    base_url = os.environ.get("TEST_BASE_URL")
    if not base_url:
        raise ValueError("TEST_BASE_URL environment variable must be set")

    print("Running v1 tasks API tests...")
    print(f"Base URL: {base_url}")
    print("=" * 80)

    test_suite = TestV1TasksAPI()
    test_suite.test_tasks_list_with_pagination_and_filters(base_url)
    test_suite.test_tasks_get_by_id_with_ocean_consistency(base_url)
    test_suite.test_tasks_tags_endpoint(base_url)
    test_suite.test_pagination_edge_cases(base_url)

    print("\n" + "=" * 80)
    print("✅ All v1 tasks API tests passed!")
