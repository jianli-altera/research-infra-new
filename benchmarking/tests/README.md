# Benchmarking Tests

This directory contains tests for the benchmarking service. Tests are automatically discovered and run in CI.

## Test Types

### Integration Tests (default)
Tests that require the deployed benchmark service. These run after deployment in CI.

**To add a new integration test:**
1. Create a test file in `benchmarking/tests/` (e.g., `test_my_feature.py`)
2. Write your tests using pytest
3. That's it! The test will automatically run in CI.

**Example:**
```python
"""Test my new feature."""

import requests


def test_my_feature(base_url, auth_headers):
    """Test that my feature works."""
    response = requests.get(f"{base_url}/my-endpoint", headers=auth_headers)
    assert response.status_code == 200
```

### Tests Requiring Database Access
Some tests require direct database access via Ocean SDK. These are marked with `@pytest.mark.requires_db` and are skipped in CI when the GitHub runner IP is not whitelisted.

**Example:**
```python
"""Tests requiring direct database access."""

import pytest
from fundamental_ocean import Ocean


@pytest.mark.requires_db
def test_ocean_consistency(base_url, auth_headers):
    """Test that API matches Ocean SDK data."""
    with Ocean() as ocean:
        # Direct database queries here
        pass
```

## Test Files

### v1 Benchmark Runs API Tests
- `test_v1_api_e2e.py`: End-to-end tests for v1 benchmark-runs API
  - Tests list/get/delete endpoints
  - Validates consistency with Ocean SDK
  - Tests pagination, filtering, and CSV export
  - Tests score fields (avg_programmatic_score, score_stats_by_type)
- `test_benchmark_runs_e2e.py`: Complete benchmark workflow test
  - Starts benchmark via POST /v1/benchmark-runs
  - Waits for completion via polling
  - Verifies programmatic score equals 10.0 for type_1 task

### v1 Tasks API Tests
- `test_v1_tasks_api.py`: Tests for v1 tasks API (4 superset tests)
  - Tests list + pagination + tag filtering (single/multiple, OR logic)
  - Tests get by ID + Ocean consistency + 404 handling
  - Tests /tags endpoint + sorting + filter integration
  - Tests pagination edge cases (validation, has_more flag)
- `test_v1_task_management.py`: V1 task CRUD operations with file uploads
  - Create/read/update/delete tasks
  - Duplicate task_id rejection (409)
  - Soft delete and recreation
  - Task versioning (/all endpoint)

### Authentication Tests
- `test_auth.py`: Unit tests for authentication module
  - JWT token extraction and validation
  - API key validation
  - Authorization header parsing
  - Combined auth with header and query param token support
- `test_routes_auth.py`: Route authentication pattern tests
  - Tests /files/ and /export-test/ endpoint auth patterns
  - Bearer token, API key, and query param token support
  - Header priority over query params
  - URL-encoded token handling

### Other Tests
- `test_benchmark_run_helpers.py`: Unit tests for benchmark run helper functions
  - Tests compute_missing_execution_status logic
- `test_task_management.py`: Legacy task management CRUD operations
- `test_sdk_runner.py`: Integration test for SdkRunner with type_1 task
- `test_verification.py`: Verification API endpoint tests

## Available Fixtures

See `conftest.py` for shared fixtures:

- `base_url`: Benchmark API base URL (session-scoped, set via `TEST_BASE_URL` env var in CI)
- `auth_headers`: Authentication headers with API key (session-scoped)
- `empty_file_path`: Path to empty Excel test data file
- `completed_type1_benchmark`: Pre-completed benchmark run (session-scoped, saves ~3 min)
  - Uses file-based locking for pytest-xdist compatibility
  - Polls v1 API for status (no direct DB access required)

## Running Tests Locally

```bash
# Run all tests
uv run pytest benchmarking/tests/

# Run only tests that don't require database access
uv run pytest benchmarking/tests/ -m "not requires_db"

# Run integration tests (requires deployed service)
TEST_BASE_URL=https://your-service.modal.run uv run pytest benchmarking/tests/

# Run integration tests in parallel (faster)
TEST_BASE_URL=https://your-service.modal.run uv run pytest benchmarking/tests/ -n auto

# Run a specific test file
uv run pytest benchmarking/tests/test_my_feature.py -v

# Run a specific test
uv run pytest benchmarking/tests/test_auth.py::TestExtractUserFromJwt -v
```

## CI Workflow

The CI workflow (`test-pr-bench.yml`) automatically:
1. Deploys a test environment
2. Runs tests against the deployed environment
3. Skips tests marked with `@pytest.mark.requires_db` (runner IP not whitelisted)
4. Tears down the test environment

**No workflow changes needed when adding tests!**
