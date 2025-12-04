"""
Shared pytest fixtures for benchmark tests.

This module provides session-scoped fixtures that are shared across
all test files to minimize benchmark execution time.

Key Benefits:
- Start benchmarks ONCE per test session
- Share completed runs across multiple test files
- Significant CI time savings (~3-6 minutes per run)

Fixtures:
- base_url: Benchmark API base URL (session-scoped, used by all tests)
- empty_file_path: Path to empty Excel file (for task management tests)
- completed_type1_benchmark: Completed type_1 benchmark run (session-scoped)

Usage in test files:
    def test_something(completed_type1_benchmark):
        run_id = completed_type1_benchmark
        # Use the run_id for testing

Pytest Markers:
- requires_db: Tests that require direct database connection via Ocean SDK
                (skipped in CI when GitHub runner IP is not whitelisted)
"""

import os
import sys
import time
from pathlib import Path

import pytest
import requests
from filelock import FileLock


def pytest_configure(config):
    """Register custom pytest markers."""
    config.addinivalue_line(
        "markers",
        "requires_db: mark test as requiring database connection via Ocean SDK "
        "(skipped in CI when runner IP is not whitelisted)",
    )


# Add parent directory of benchmarking to Python path for imports
# This allows tests to import from benchmarking.service.* modules
project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from benchmarking.deployment.modal_constants import BENCHMARK_SERVICE
from benchmarking.deployment.modal_utils import get_modal_url

DEFAULT_BASE_URL = get_modal_url(BENCHMARK_SERVICE, "benchmark-api")


@pytest.fixture(scope="session")
def base_url():
    """
    Base URL for the benchmarking service API.

    Session-scoped so all tests use the same URL.
    Can be overridden via TEST_BASE_URL environment variable for CI/CD testing.
    """
    return os.environ.get("TEST_BASE_URL", DEFAULT_BASE_URL)


@pytest.fixture(scope="session")
def empty_file_path():
    """Path to the empty Excel file for testing."""
    return Path(__file__).parent / "data" / "empty_file.xlsx"


def get_auth_headers():
    """
    Get authentication headers for API requests.

    Uses BENCHMARK_API_KEY environment variable if available.
    Returns empty dict if no API key is configured.
    """
    api_key = os.environ.get("BENCHMARK_API_KEY")
    if api_key:
        return {"Authorization": f"ApiKey {api_key}"}
    return {}


@pytest.fixture(scope="session")
def auth_headers():
    """
    Pytest fixture for authentication headers.

    Returns headers dict with API key for authenticated requests.
    """
    return get_auth_headers()


@pytest.fixture(scope="session")
def completed_type1_benchmark(base_url, tmp_path_factory):
    """
    Start a type_1 benchmark ONCE and share across ALL test files.

    This fixture:
    1. Starts a type_1 benchmark via v1 API (1 task, programmatic verification)
    2. Waits for completion using v1 API (no Ocean SDK - avoids DB whitelist issues)
    3. Returns the run_id for all tests to use

    Used by:
    - test_v1_api_e2e.py (v1 API consistency tests)
    - Any future tests needing a simple completed benchmark

    Benefits:
    - Runs ONCE per test session (not per file, not per test)
    - Saves ~3 minutes per additional test file using it
    - Consistent test data across all tests
    - Works with pytest-xdist using file-based locking
    - Does NOT require direct database access (uses v1 API for status polling)

    Returns:
        str: The benchmark_run_id of the completed run
    """
    # Use file-based locking to ensure only one worker creates the benchmark
    root_tmp_dir = tmp_path_factory.getbasetemp().parent
    lock_file = root_tmp_dir / "benchmark_fixture.lock"
    data_file = root_tmp_dir / "benchmark_run_id.txt"

    with FileLock(str(lock_file)):
        # Check if another worker already created the benchmark
        if data_file.exists():
            benchmark_run_id = data_file.read_text().strip()
            print(
                f"\n   📦 [SESSION FIXTURE] Reusing shared benchmark: {benchmark_run_id}"
            )
            return benchmark_run_id

        print("\n" + "=" * 80)
        print("🚀 [SESSION FIXTURE] Starting shared type_1 benchmark via v1 API")
        print("   This benchmark will be shared across ALL test files and workers")
        print("=" * 80)

        # Start benchmark with type_1 task using v1 API
        task_id = "type_1"
        payload = {
            "task_runs": {
                task_id: {
                    "task_id": task_id,
                    "task_repeat_count": 1,
                    "verifier_repeat_counts_per_task_repeat": {
                        "accuracy_verification": 1
                    },
                }
            },
            "model": "claude-sonnet-4-5-20250929",
            "agent_server_url": "https://staging-agent.fundamentalresearch.ai",
            "api_url": "https://staging.tryshortcut.ai",
            "bypass_rate_limit": False,
        }

        headers = get_auth_headers()

        response = requests.post(
            f"{base_url}/v1/benchmark-runs",
            json=payload,
            headers=headers,
            timeout=120,  # 2 minutes for starting benchmark
        )

        assert response.status_code == 201, (
            f"Failed to start benchmark: {response.text}"
        )

        result = response.json()
        benchmark_run_id = result["benchmark_run_id"]

        print(f"\n   ✅ Started benchmark: {benchmark_run_id}")
        print("   ⏳ Waiting for completion via v1 API (max 15 minutes)...")

        # Wait for completion using v1 API (not Ocean SDK - avoids DB whitelist issues)
        start_time = time.time()
        timeout = 15 * 60  # 15 minutes
        poll_interval = 10  # Poll every 10 seconds
        completed = False

        while time.time() - start_time < timeout:
            try:
                # Poll status via v1 API
                status_response = requests.get(
                    f"{base_url}/v1/benchmark-runs/{benchmark_run_id}",
                    headers=headers,
                    timeout=30,
                )

                if status_response.status_code == 200:
                    run_data = status_response.json()
                    status = run_data.get("status")
                    elapsed = int(time.time() - start_time)

                    # Check if benchmark is completed
                    if status == "completed":
                        completed = True
                        print(f"\n   ✅ Benchmark completed in {elapsed}s")
                        break
                    elif status in ["cancelled", "failed"]:
                        raise AssertionError(f"Benchmark ended with status: {status}")
                    else:
                        print(f"   [{elapsed}s] Status: {status}")

            except AssertionError:
                raise
            except Exception as e:
                print(f"   ⚠️  Status check failed: {e}")

            time.sleep(poll_interval)

        # Assert completion
        assert completed, f"Benchmark did not complete within {timeout}s"

        print(f"\n   ✅ [SESSION FIXTURE] Shared benchmark ready: {benchmark_run_id}")
        print("   📦 This run will be used by multiple test files and workers")
        print("=" * 80 + "\n")

        # Save run_id to file for other workers to use
        data_file.write_text(benchmark_run_id)

        # Return run_id for all tests to use
        return benchmark_run_id
