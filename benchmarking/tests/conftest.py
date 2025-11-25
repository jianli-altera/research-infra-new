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
"""

import os
import sys
import time
from pathlib import Path

import pytest
import requests
from filelock import FileLock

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
    1. Starts a type_1 benchmark (1 task, programmatic verification)
    2. Waits for completion (max 5 minutes)
    3. Returns the run_id for all tests to use

    Used by:
    - test_benchmark_e2e.py (programmatic score verification)
    - test_v1_api_e2e.py (v1 API consistency tests)
    - Any future tests needing a simple completed benchmark

    Benefits:
    - Runs ONCE per test session (not per file, not per test)
    - Saves ~3 minutes per additional test file using it
    - Consistent test data across all tests
    - Works with pytest-xdist using file-based locking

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
        print("🚀 [SESSION FIXTURE] Starting shared type_1 benchmark")
        print("   This benchmark will be shared across ALL test files and workers")
        print("=" * 80)

        # Start benchmark with type_1 task
        payload = {
            "tests": {"type_1": 1},  # Single type_1 task
            "target_url": "https://staging.tryshortcut.ai",
            "num_verification_runs": 1,  # Enable programmatic verification
            "programmatic_only": True,  # Skip AI verification for speed
            "repeat_count": 1,
        }

        headers = get_auth_headers()

        response = requests.post(
            f"{base_url}/start-benchmark",
            json=payload,
            headers=headers,
            timeout=120,  # 2 minutes for starting benchmark
        )

        assert response.status_code == 200, (
            f"Failed to start benchmark: {response.text}"
        )

        result = response.json()
        benchmark_run_id = result["request_id"]

        print(f"\n   ✅ Started benchmark: {benchmark_run_id}")
        print("   ⏳ Waiting for completion (max 15 minutes)...")

        # Wait for completion
        start_time = time.time()
        timeout = 15 * 60  # 15 minutes
        poll_interval = 10  # Poll every 10 seconds
        completed = False

        while time.time() - start_time < timeout:
            try:
                status_response = requests.get(
                    f"{base_url}/runs/{benchmark_run_id}/status",
                    headers=headers,
                    timeout=60,  # 1 minute for status checks
                )

                if status_response.status_code == 200:
                    status = status_response.json()
                    completed_stage1 = status.get("completed_stage1", 0)
                    completed_programmatic = status.get("completed_programmatic", 0)

                    elapsed = int(time.time() - start_time)

                    # Check if everything is done
                    if completed_stage1 >= 1 and completed_programmatic >= 1:
                        completed = True
                        print(f"\n   ✅ Benchmark completed in {elapsed}s")
                        break

            except requests.exceptions.RequestException as e:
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
