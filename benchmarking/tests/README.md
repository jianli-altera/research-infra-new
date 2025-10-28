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


def test_my_feature(base_url):
    """Test that my feature works."""
    response = requests.get(f"{base_url}/my-endpoint")
    assert response.status_code == 200
```

### Unit Tests
Fast tests that don't require deployment. These run in parallel with deployment.

**To add a new unit test:**
1. Create a test file in `benchmarking/tests/`
2. Add `pytestmark = pytest.mark.unit` at the module level
3. Write your tests

**Example:**
```python
"""Unit tests for my module."""

import pytest

pytestmark = pytest.mark.unit


def test_my_function():
    """Test my function."""
    from benchmarking.service.my_module import my_function

    assert my_function(1, 2) == 3
```

### Skipping Tests in CI
Tests that should be skipped in CI (e.g., slow tests, flaky tests, or tests for deprecated features).

**To skip a test in CI:**
1. Add `pytestmark = pytest.mark.skip_ci` at the module level
2. The test will be skipped in CI but can still be run locally

**Example:**
```python
"""Tests for deprecated v1 API."""

import pytest

pytestmark = pytest.mark.skip_ci


def test_old_feature():
    """Test deprecated feature."""
    # This test runs locally but is skipped in CI
    pass
```

## Available Fixtures

See `conftest.py` for shared fixtures:

- `base_url`: Benchmark API base URL (set via `TEST_BASE_URL` env var in CI)
- `empty_file_path`: Path to test data file
- `completed_type1_benchmark`: Pre-completed benchmark run (session-scoped, saves ~3 min)

## Running Tests Locally

```bash
# Run all tests
uv run pytest tests/

# Run only unit tests
uv run pytest tests/ -m unit

# Run only integration tests (requires deployed service)
TEST_BASE_URL=https://your-service.modal.run uv run pytest tests/ -m "not unit"

# Run integration tests in parallel (faster)
TEST_BASE_URL=https://your-service.modal.run uv run pytest tests/ -m "not unit" -n auto

# Run tests that are skipped in CI
uv run pytest tests/ -m skip_ci

# Run the same tests that CI runs (excludes unit and skip_ci)
TEST_BASE_URL=https://your-service.modal.run uv run pytest tests/ -m "not unit and not skip_ci" -n auto

# Run a specific test file
uv run pytest tests/test_my_feature.py -v
```

## CI Workflow

The CI workflow (`test-pr-bench.yml`) automatically:
1. Deploys a test environment
2. Runs unit tests in parallel (marked with `@pytest.mark.unit`)
3. Runs integration tests against the deployed environment (all other tests)
4. Tears down the test environment

**No workflow changes needed when adding tests!**
