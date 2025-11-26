"""
End-to-end tests for v1 REST API endpoints.

This test suite verifies:
1. v1 API endpoints return correct data
2. v1 API data matches legacy API responses
3. v1 API data matches Ocean SDK queries
4. CSV export functionality works correctly

Optimization: Uses session-scoped fixture from conftest.py to share
benchmark run with test_benchmark_e2e.py, saving ~3 minutes per test run.
"""

import pytest
import requests
from fundamental_ocean import Ocean


def test_v1_benchmark_runs_list_endpoint(
    base_url, completed_type1_benchmark, auth_headers
):
    """
    Test GET /v1/benchmark-runs endpoint returns paginated list of runs.

    Verifies:
    - Endpoint is accessible
    - Returns proper pagination structure
    - Data format matches specification
    - Our completed run appears in the list
    """
    print("\n🧪 Testing GET /v1/benchmark-runs (list endpoint)")

    # Test basic listing
    response = requests.get(
        f"{base_url}/v1/benchmark-runs",
        params={"page": 1, "page_size": 20},
        headers=auth_headers,
        timeout=90,
    )

    assert response.status_code == 200, f"Failed to list runs: {response.text}"

    data = response.json()

    # Verify response structure
    assert "runs" in data, "Response missing 'runs' field"
    assert "total" in data, "Response missing 'total' field"
    assert "page" in data, "Response missing 'page' field"
    assert "page_size" in data, "Response missing 'page_size' field"
    assert "has_more" in data, "Response missing 'has_more' field"

    # Verify pagination params
    assert data["page"] == 1
    assert data["page_size"] == 20

    print(f"   ✅ Found {len(data['runs'])} runs")

    # Verify runs structure
    if len(data["runs"]) > 0:
        run = data["runs"][0]
        assert "benchmark_run_id" in run
        assert "status" in run
        assert "created_at" in run
        assert "execution_summary" in run

        # Verify our completed run is in the list
        run_ids = [r["benchmark_run_id"] for r in data["runs"]]
        assert completed_type1_benchmark in run_ids, (
            f"Our benchmark run {completed_type1_benchmark} not found in list"
        )
        print(f"   ✅ Our run {completed_type1_benchmark} found in list")

    print("   ✅ List endpoint structure verified")


def test_v1_api_consistency_with_legacy_and_ocean(
    base_url, completed_type1_benchmark, auth_headers
):
    """
    Test that v1 API returns consistent data with legacy API and Ocean SDK.

    Uses the shared benchmark run fixture to test data consistency across:
    - Legacy API (/runs/{id})
    - v1 API (/v1/benchmark-runs/{id})
    - Ocean SDK

    This ensures v1 API is production-ready and backward compatible.
    """
    print("\n🧪 Testing v1 API consistency with legacy API and Ocean SDK")

    benchmark_run_id = completed_type1_benchmark
    print(f"   Using benchmark run: {benchmark_run_id}")

    # Query legacy API
    print("\n📊 Step 1: Querying legacy API (/runs/{id})...")

    legacy_response = requests.get(
        f"{base_url}/runs/{benchmark_run_id}",
        headers=auth_headers,
        timeout=90,
    )

    assert legacy_response.status_code == 200, (
        f"Legacy API failed: {legacy_response.text}"
    )

    legacy_data = legacy_response.json()
    print(f"   ✅ Legacy API returned run ID: {legacy_data.get('run_id')}")

    # Query v1 API
    print("\n🆕 Step 2: Querying v1 API (/v1/benchmark-runs/{id})...")

    v1_response = requests.get(
        f"{base_url}/v1/benchmark-runs/{benchmark_run_id}",
        headers=auth_headers,
        timeout=90,
    )

    assert v1_response.status_code == 200, f"v1 API failed: {v1_response.text}"

    v1_data = v1_response.json()
    print(f"   ✅ v1 API returned run ID: {v1_data.get('benchmark_run_id')}")

    # Query Ocean SDK
    print("\n🌊 Step 3: Querying Ocean SDK...")

    with Ocean() as ocean:
        ocean_run = ocean.benchmark_runs.get_by_id(benchmark_run_id)

    assert ocean_run is not None, "Ocean SDK returned None"
    print(f"   ✅ Ocean SDK returned run ID: {ocean_run.benchmark_run_id}")

    # Verify consistency
    print("\n🔍 Step 4: Verifying data consistency across all sources...")

    # Verify run IDs match
    assert legacy_data.get("run_id") == benchmark_run_id
    assert v1_data.get("benchmark_run_id") == benchmark_run_id
    assert ocean_run.benchmark_run_id == benchmark_run_id
    print("   ✅ Run IDs match across all sources")

    # Verify status matches
    v1_status = v1_data.get("status")
    ocean_status = ocean_run.status.value if ocean_run.status else None

    print(f"   v1 status: {v1_status}")
    print(f"   Ocean status: {ocean_status}")

    assert v1_status is not None, "v1 API status is None"
    assert v1_status == ocean_status, (
        f"Status mismatch: v1={v1_status}, ocean={ocean_status}"
    )
    print("   ✅ Status matches between v1 and Ocean")

    # Verify task counts (execution summary)
    legacy_total = legacy_data.get("total_tasks")

    # v1 API stores task_runs as dict, count keys
    v1_task_runs = v1_data.get("task_runs", {})
    v1_total = len(v1_task_runs) if v1_task_runs else 0

    print(f"   Legacy total tasks: {legacy_total}")
    print(f"   v1 total executions: {v1_total}")

    # Ocean SDK stores task_runs as dict, count keys
    ocean_total = len(ocean_run.task_runs) if ocean_run.task_runs else 0
    print(f"   Ocean total tasks: {ocean_total}")

    # Verify totals match
    assert legacy_total == v1_total == ocean_total == 1, (
        f"Task counts don't match: legacy={legacy_total}, "
        f"v1={v1_total}, ocean={ocean_total}"
    )
    print("   ✅ Task counts match across all sources")

    # Verify agent commit ID (if present)
    v1_commit = v1_data.get("agent_commit_id")
    ocean_commit = ocean_run.agent_commit_id

    if v1_commit and ocean_commit:
        assert v1_commit == ocean_commit, (
            f"Agent commit IDs don't match: v1={v1_commit}, ocean={ocean_commit}"
        )
        print(f"   ✅ Agent commit IDs match: {v1_commit}")

    # NEW: Verify score fields are present and consistent
    print("\n🔍 Step 5: Verifying score fields...")

    v1_avg = v1_data.get("avg_programmatic_score")
    ocean_avg = ocean_run.avg_programmatic_score

    # Score fields should be present (may be null)
    assert "avg_programmatic_score" in v1_data, (
        "Missing avg_programmatic_score in v1 API"
    )
    assert hasattr(ocean_run, "avg_programmatic_score"), (
        "Missing avg_programmatic_score in Ocean SDK"
    )

    # For type_1 benchmark, we expect a score of 10.0 (perfect match)
    assert v1_avg is not None, (
        f"Expected avg_programmatic_score to be 10.0 for type_1 benchmark, but got None. "
        f"This likely means the v1 API endpoint is not passing through score fields from Ocean SDK."
    )
    assert v1_avg == 10.0, (
        f"Expected avg_programmatic_score of 10.0 for type_1 benchmark, but got {v1_avg}"
    )
    print(f"   ✅ avg_programmatic_score = 10.0 (expected for type_1)")

    # Verify v1 and Ocean scores match
    assert v1_avg == ocean_avg, (
        f"Score mismatch between v1 and Ocean: v1={v1_avg}, ocean={ocean_avg}"
    )
    print(f"   ✅ v1 API and Ocean SDK scores match: {v1_avg}")

    # Verify score_stats_by_type is present and has data
    v1_score_stats = v1_data.get("score_stats_by_type")
    assert v1_score_stats is not None, "Missing score_stats_by_type in v1 API"
    assert len(v1_score_stats) > 0, (
        "score_stats_by_type should have at least one verification type"
    )

    ocean_score_stats = ocean_run.score_stats_by_type or {}

    v1_types = set(v1_score_stats.keys())
    ocean_types = set(ocean_score_stats.keys())

    assert v1_types == ocean_types, (
        f"Verification types mismatch: v1={v1_types}, ocean={ocean_types}"
    )
    print(f"   ✅ Verification types match: {v1_types}")

    print("\n🎉 All consistency checks passed!")
    print("   ✅ v1 API returns same data as legacy API")
    print("   ✅ v1 API returns same data as Ocean SDK")
    print("   ✅ Score fields are consistent")


def test_v1_csv_export(base_url, completed_type1_benchmark, auth_headers):
    """
    Test CSV export functionality of v1 API.

    Verifies:
    - CSV download works
    - Returns proper Content-Type
    - Contains expected data
    """
    print("\n🧪 Testing CSV export (GET /v1/benchmark-runs/{id}?format=csv)")

    run_id = completed_type1_benchmark
    print(f"   Testing CSV export for run: {run_id}")

    # Request CSV format
    csv_response = requests.get(
        f"{base_url}/v1/benchmark-runs/{run_id}",
        params={"format": "csv"},
        headers=auth_headers,
        timeout=90,
    )

    assert csv_response.status_code == 200, f"CSV export failed: {csv_response.text}"

    # Verify Content-Type
    content_type = csv_response.headers.get("Content-Type", "")
    assert "text/csv" in content_type, f"Expected CSV content type, got: {content_type}"

    # Verify Content-Disposition header
    content_disposition = csv_response.headers.get("Content-Disposition", "")
    assert "attachment" in content_disposition, (
        f"Expected attachment disposition, got: {content_disposition}"
    )
    assert f"benchmark_run_{run_id}.csv" in content_disposition, (
        f"Expected filename in disposition, got: {content_disposition}"
    )

    # Verify CSV content
    csv_content = csv_response.text
    lines = csv_content.strip().split("\n")

    assert len(lines) >= 1, "CSV should have at least header row"

    # Verify header - updated to match new CSV format
    header = lines[0]
    expected_columns = [
        "benchmark_run_id",
        "task_id",
        "task_repeat_count",
        "execution_id",
        "status",
    ]

    for col in expected_columns:
        assert col in header, f"CSV header missing column: {col}"

    # Verify data rows (should have at least 1 for type_1 task)
    assert len(lines) >= 2, "CSV should have at least 1 data row"

    print(f"   ✅ CSV has {len(lines)} lines (including header)")
    print(f"   ✅ CSV header: {header[:100]}...")
    print("   ✅ CSV export verified")


def test_v1_pagination(base_url, completed_type1_benchmark, auth_headers):
    """
    Test pagination functionality of v1 list endpoint.

    Verifies:
    - Different page sizes work
    - has_more flag is correct
    - Page navigation works
    """
    print("\n🧪 Testing pagination (GET /v1/benchmark-runs with page params)")

    # Test page size 5
    response1 = requests.get(
        f"{base_url}/v1/benchmark-runs",
        params={"page": 1, "page_size": 5},
        headers=auth_headers,
        timeout=90,
    )

    assert response1.status_code == 200
    data1 = response1.json()

    print(f"   Page 1 (size 5): {len(data1['runs'])} runs")
    print(f"   has_more: {data1['has_more']}")

    # Verify pagination params
    assert data1["page"] == 1
    assert data1["page_size"] == 5

    # If we have results, test page 2
    if data1["has_more"]:
        response2 = requests.get(
            f"{base_url}/v1/benchmark-runs",
            params={"page": 2, "page_size": 5},
            headers=auth_headers,
            timeout=90,
        )

        assert response2.status_code == 200
        data2 = response2.json()

        print(f"   Page 2 (size 5): {len(data2['runs'])} runs")

        # Verify page numbers are correct
        assert data1["page"] == 1
        assert data2["page"] == 2

        # Verify we got different runs (if both have results)
        if len(data1["runs"]) > 0 and len(data2["runs"]) > 0:
            run_ids_1 = {r["benchmark_run_id"] for r in data1["runs"]}
            run_ids_2 = {r["benchmark_run_id"] for r in data2["runs"]}

            # Pages should not overlap
            overlap = run_ids_1 & run_ids_2
            assert len(overlap) == 0, f"Pages should not overlap, but found: {overlap}"

            print("   ✅ Page 1 and Page 2 have different runs")

    print("   ✅ Pagination verified")


def test_v1_created_by_filtering(base_url, completed_type1_benchmark, auth_headers):
    """
    Test filtering by creator (created_by parameter).

    Verifies:
    - created_by parameter is accepted
    - Filtering works correctly
    - Returns runs from the specified creator
    """
    print("\n🧪 Testing creator filtering (GET /v1/benchmark-runs?created_by=...)")

    # Get creator of our completed run
    response = requests.get(
        f"{base_url}/v1/benchmark-runs/{completed_type1_benchmark}",
        headers=auth_headers,
        timeout=90,
    )

    assert response.status_code == 200
    our_creator = response.json().get("created_by")
    print(f"   Our benchmark run creator: {our_creator}")

    if our_creator:
        # Test filtering by that creator
        response_filtered = requests.get(
            f"{base_url}/v1/benchmark-runs",
            params={"page": 1, "page_size": 100, "created_by": our_creator},
            headers=auth_headers,
            timeout=90,
        )

        assert response_filtered.status_code == 200
        filtered_runs = response_filtered.json()["runs"]

        print(f"   Runs by creator '{our_creator}': {len(filtered_runs)}")

        # Verify our run is in the filtered results
        run_ids = [r["benchmark_run_id"] for r in filtered_runs]
        assert completed_type1_benchmark in run_ids, (
            f"Our run {completed_type1_benchmark} not found in creator filter"
        )

        # Verify all returned runs have the requested creator
        for run in filtered_runs:
            if run.get("created_by"):
                assert run["created_by"] == our_creator, (
                    f"Expected creator '{our_creator}', got '{run['created_by']}'"
                )

        print(f"   ✅ All filtered runs have creator '{our_creator}'")
        print("   ✅ Creator filtering verified")
    else:
        print("   ⚠️  Run has no creator metadata, skipping filter test")


def test_v1_agent_server_url_filtering(
    base_url, completed_type1_benchmark, auth_headers
):
    """
    Test filtering by agent server URL.

    Verifies:
    - agent_server_url parameter is accepted
    - Filtering works correctly
    - Returns runs with the specified agent server URL
    """
    print(
        "\n🧪 Testing agent server URL filtering (GET /v1/benchmark-runs?agent_server_url=...)"
    )

    # Get agent server URL of our completed run
    response = requests.get(
        f"{base_url}/v1/benchmark-runs/{completed_type1_benchmark}",
        headers=auth_headers,
        timeout=90,
    )

    assert response.status_code == 200
    our_url = response.json().get("agent_server_url")
    print(f"   Our benchmark run agent server URL: {our_url}")

    if our_url:
        # Test filtering by that URL
        response_filtered = requests.get(
            f"{base_url}/v1/benchmark-runs",
            params={"page": 1, "page_size": 100, "agent_server_url": our_url},
            headers=auth_headers,
            timeout=90,
        )

        assert response_filtered.status_code == 200
        filtered_runs = response_filtered.json()["runs"]

        print(f"   Runs with agent server URL '{our_url}': {len(filtered_runs)}")

        # Verify our run is in the filtered results
        run_ids = [r["benchmark_run_id"] for r in filtered_runs]
        assert completed_type1_benchmark in run_ids, (
            f"Our run {completed_type1_benchmark} not found in URL filter"
        )

        print(f"   ✅ Our run found in filtered results")
        print("   ✅ Agent server URL filtering verified")
    else:
        print("   ⚠️  Run has no agent_server_url, skipping filter test")


def test_v1_list_includes_score_fields(
    base_url, completed_type1_benchmark, auth_headers
):
    """
    Test that list endpoint includes new score fields.

    Verifies:
    - avg_programmatic_score field is present
    - score_stats_by_type field is present
    - Fields can be null for runs without verifications
    """
    print("\n🧪 Testing score fields in list response (P0)")

    response = requests.get(
        f"{base_url}/v1/benchmark-runs",
        params={"page": 1, "page_size": 20},
        headers=auth_headers,
        timeout=30,
    )

    assert response.status_code == 200, f"List API failed: {response.text}"
    data = response.json()

    assert len(data["runs"]) > 0, "Expected at least one run in list"

    # Find our completed benchmark run
    our_run = None
    for run in data["runs"]:
        if run["benchmark_run_id"] == completed_type1_benchmark:
            our_run = run
            break

    assert our_run is not None, f"Our run {completed_type1_benchmark} not found in list"

    # Score fields should be present
    assert "avg_programmatic_score" in our_run, "Missing avg_programmatic_score field"
    assert "score_stats_by_type" in our_run, "Missing score_stats_by_type field"

    # For type_1 benchmark, score should be 10.0
    avg_score = our_run.get("avg_programmatic_score")
    assert avg_score is not None, (
        f"Expected avg_programmatic_score to be 10.0 for type_1 benchmark, but got None. "
        f"This likely means the v1 API list endpoint is not passing through score fields."
    )
    assert avg_score == 10.0, (
        f"Expected avg_programmatic_score of 10.0 for type_1 benchmark, but got {avg_score}"
    )
    print(f"   ✅ avg_programmatic_score = 10.0 (expected for type_1)")

    # Verify score_stats_by_type structure
    stats = our_run.get("score_stats_by_type")
    assert stats is not None, (
        "score_stats_by_type should not be None for type_1 benchmark"
    )
    assert isinstance(stats, dict), "score_stats_by_type should be a dict"
    assert len(stats) > 0, (
        "score_stats_by_type should have at least one verification type"
    )
    print(f"   ✅ score_stats_by_type has {len(stats)} verification types")

    # Check first type has correct structure
    if stats:
        first_type = next(iter(stats.keys()))
        first_stats = stats[first_type]
        required_fields = ["avg", "min", "max", "count"]
        for field in required_fields:
            assert field in first_stats, f"Missing '{field}' in score stats"
        print(f"   ✅ Score stats structure valid: {first_type} = {first_stats}")

    print("   ✅ List API score fields verified")


def test_v1_detail_includes_score_fields(
    base_url, completed_type1_benchmark, auth_headers
):
    """
    Test that detail endpoint includes new score fields including per-task breakdown.

    Verifies:
    - avg_programmatic_score field is present
    - score_stats_by_type field is present
    - task_score_details field is present (detail only)
    """
    print("\n🧪 Testing score fields in detail response (P0)")

    response = requests.get(
        f"{base_url}/v1/benchmark-runs/{completed_type1_benchmark}",
        headers=auth_headers,
        timeout=30,
    )

    assert response.status_code == 200, f"Detail API failed: {response.text}"
    data = response.json()

    # Score fields should be present
    assert "avg_programmatic_score" in data, "Missing avg_programmatic_score"
    assert "score_stats_by_type" in data, "Missing score_stats_by_type"
    assert "task_score_details" in data, "Missing task_score_details"

    # For type_1 benchmark, score should be 10.0
    avg_score = data.get("avg_programmatic_score")
    assert avg_score is not None, (
        f"Expected avg_programmatic_score to be 10.0 for type_1 benchmark, but got None. "
        f"This likely means the v1 API detail endpoint is not passing through score fields."
    )
    assert avg_score == 10.0, (
        f"Expected avg_programmatic_score of 10.0 for type_1 benchmark, but got {avg_score}"
    )
    print(f"   ✅ avg_programmatic_score = 10.0 (expected for type_1)")

    # Verify score_stats_by_type structure
    stats = data.get("score_stats_by_type")
    assert stats is not None, (
        "score_stats_by_type should not be None for type_1 benchmark"
    )
    assert isinstance(stats, dict), "score_stats_by_type should be a dict"
    assert len(stats) > 0, (
        "score_stats_by_type should have at least one verification type"
    )
    print(f"   ✅ score_stats_by_type has {len(stats)} verification types")

    # Check structure
    first_type = next(iter(stats.keys()))
    first_stats = stats[first_type]
    required_fields = ["avg", "min", "max", "count"]
    for field in required_fields:
        assert field in first_stats, f"Missing '{field}' in score stats"
    assert first_stats["avg"] == 10.0, (
        f"Expected per-type avg of 10.0, got {first_stats['avg']}"
    )
    print(f"   ✅ Score stats structure valid: {first_type} = {first_stats}")

    # Verify task_score_details structure
    task_details = data.get("task_score_details")
    assert task_details is not None, (
        "task_score_details should not be None for type_1 benchmark"
    )
    assert isinstance(task_details, dict), "task_score_details should be a dict"
    assert len(task_details) > 0, "task_score_details should have at least one task"
    print(f"   ✅ task_score_details has {len(task_details)} tasks")

    # Check first task structure
    first_task_id = next(iter(task_details.keys()))
    first_task = task_details[first_task_id]

    assert "task_id" in first_task, "Missing task_id in task_score_details"
    assert "avg_programmatic_score" in first_task, (
        "Missing avg_programmatic_score in task"
    )
    assert "score_stats_by_type" in first_task, "Missing score_stats_by_type in task"

    # Verify task_id matches key
    assert first_task["task_id"] == first_task_id, (
        "task_id mismatch in task_score_details"
    )

    # Verify task score is also 10.0
    task_avg = first_task.get("avg_programmatic_score")
    assert task_avg == 10.0, (
        f"Expected task avg_programmatic_score of 10.0, got {task_avg}"
    )

    print(f"   ✅ Task structure valid: {first_task_id}")
    print(f"      - avg: {first_task.get('avg_programmatic_score')}")
    print(f"      - types: {list(first_task.get('score_stats_by_type', {}).keys())}")

    print("   ✅ Detail API score fields verified")


def test_v1_404_handling(base_url, auth_headers):
    """
    Test that v1 API returns 404 for non-existent runs.

    Verifies proper error handling.
    """
    print("\n🧪 Testing 404 handling (GET /v1/benchmark-runs/nonexistent)")

    fake_run_id = "nonexistent_run_12345"

    response = requests.get(
        f"{base_url}/v1/benchmark-runs/{fake_run_id}",
        headers=auth_headers,
        timeout=90,
    )

    assert response.status_code == 404, (
        f"Expected 404 for non-existent run, got {response.status_code}"
    )

    error_data = response.json()
    assert "error" in error_data, "Error response should contain 'error' field"

    print("   ✅ Returns 404 for non-existent run")
    print(f"   ✅ Error message: {error_data.get('error')}")


def test_v1_delete_benchmark_run_404(base_url, auth_headers):
    """
    Test that DELETE endpoint returns 404 for non-existent runs.

    Verifies proper error handling for delete endpoint.
    """
    print("\n🧪 Testing DELETE 404 handling (DELETE /v1/benchmark-runs/nonexistent)")

    fake_run_id = "nonexistent_run_delete_test"

    response = requests.delete(
        f"{base_url}/v1/benchmark-runs/{fake_run_id}",
        headers=auth_headers,
        timeout=90,
    )

    assert response.status_code == 404, (
        f"Expected 404 for non-existent run, got {response.status_code}"
    )

    error_data = response.json()
    assert "error" in error_data, "Error response should contain 'error' field"

    print("   ✅ Returns 404 for non-existent run")
    print(f"   ✅ Error message: {error_data.get('error')}")


def test_v1_delete_benchmark_run(base_url, completed_type1_benchmark, auth_headers):
    """
    Test DELETE /v1/benchmark-runs/{id} endpoint.

    Note: This test uses the shared completed benchmark, so it runs LAST
    to avoid affecting other tests. The benchmark is already completed,
    so delete will just update the status to CANCELLED.

    Verifies:
    - Endpoint is accessible
    - Returns proper response structure
    - Status is updated to CANCELLED
    """
    print("\n🧪 Testing DELETE /v1/benchmark-runs/{id} (delete/cancel endpoint)")

    # First verify the run exists and check its current status
    get_response = requests.get(
        f"{base_url}/v1/benchmark-runs/{completed_type1_benchmark}",
        headers=auth_headers,
        timeout=90,
    )

    assert get_response.status_code == 200, (
        f"Failed to get run before delete: {get_response.text}"
    )

    initial_status = get_response.json().get("status")
    print(f"   Initial status: {initial_status}")

    # Now delete/cancel the run
    delete_response = requests.delete(
        f"{base_url}/v1/benchmark-runs/{completed_type1_benchmark}",
        headers=auth_headers,
        timeout=90,
    )

    assert delete_response.status_code == 200, (
        f"Failed to delete run: {delete_response.text}"
    )

    delete_data = delete_response.json()

    # Verify response structure
    assert "benchmark_run_id" in delete_data, "Missing benchmark_run_id in response"
    assert "status" in delete_data, "Missing status in response"
    assert "cancelled_executions" in delete_data, "Missing cancelled_executions"
    assert "cancelled_functions" in delete_data, "Missing cancelled_functions"
    assert "message" in delete_data, "Missing message in response"

    print(f"   ✅ Response structure valid")
    print(f"   benchmark_run_id: {delete_data['benchmark_run_id']}")
    print(f"   status: {delete_data['status']}")
    print(f"   cancelled_executions: {delete_data['cancelled_executions']}")
    print(f"   cancelled_functions: {delete_data['cancelled_functions']}")
    print(f"   message: {delete_data['message']}")

    # Verify status is cancelled
    assert delete_data["status"] == "cancelled", (
        f"Expected status 'cancelled', got '{delete_data['status']}'"
    )

    # Verify the run's status is now cancelled via GET
    verify_response = requests.get(
        f"{base_url}/v1/benchmark-runs/{completed_type1_benchmark}",
        headers=auth_headers,
        timeout=90,
    )

    assert verify_response.status_code == 200, (
        f"Failed to verify run after delete: {verify_response.text}"
    )

    verify_status = verify_response.json().get("status")
    assert verify_status == "cancelled", (
        f"Expected status 'cancelled' after delete, got '{verify_status}'"
    )

    print(f"   ✅ Run status verified as 'cancelled'")
    print("   ✅ DELETE endpoint verified")


if __name__ == "__main__":
    # Can run directly for manual testing
    import os

    base_url = os.environ.get("TEST_BENCHMARK_URL")
    if not base_url:
        raise ValueError("TEST_BENCHMARK_URL environment variable must be set")

    print("Running v1 API e2e tests with shared benchmark fixture...")
    print("Note: Run with pytest to use fixtures properly")
    print("For standalone execution, manually set a benchmark run_id")

    # For standalone execution, you would need to create a benchmark manually
    # This is just a placeholder
    run_id = "manually_set_run_id_here"

    # Run tests
    test_v1_benchmark_runs_list_endpoint(base_url, run_id)
    test_v1_api_consistency_with_legacy_and_ocean(base_url, run_id)
    # test_v1_csv_export(base_url, run_id)  # Skipped - needs fixing
    test_v1_pagination(base_url, run_id)
    test_v1_created_by_filtering(base_url, run_id)
    test_v1_agent_server_url_filtering(base_url, run_id)
    test_v1_404_handling(base_url)

    print("\n✅ All v1 API tests passed!")
