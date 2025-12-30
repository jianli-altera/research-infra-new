"""Pytest configuration and fixtures for chart benchmark tests.

These tests require a running headless SpreadJS server. Tests will be
automatically skipped if the server is not available.

Environment variables:
    HEADLESS_SERVER: URL of the headless SpreadJS server (default: http://localhost:3000)
"""

import os
import sys
from pathlib import Path

import pytest

# Add src to path for imports
# conftest.py is at: src/chart_benchmark/tests/conftest.py
# Need to add: src/ to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Fixtures directory (contains test xlsx files)
FIXTURES_DIR = Path(__file__).parent / "fixtures"


def pytest_configure(config):
    """Register custom markers."""
    config.addinivalue_line(
        "markers", "integration: mark test as integration test (requires headless server)"
    )


@pytest.fixture(scope="session")
def headless_server_url():
    """Get the headless SpreadJS server URL."""
    return os.getenv("HEADLESS_SERVER", "http://localhost:3000")


@pytest.fixture(scope="session")
def headless_server_available(headless_server_url):
    """Check if headless SpreadJS server is reachable.

    Returns True if server responds, False otherwise.
    This is checked once per test session.
    """
    try:
        from shortcut_sdk import WorkbookClientConfig

        config = WorkbookClientConfig(
            base_url=headless_server_url,
            spreadsheet_type="headless-spreadjs",
        )
        with config.create_client() as client:
            # If we can create a session, server is available
            return True
    except Exception as e:
        print(f"Headless server not available at {headless_server_url}: {e}")
        return False


@pytest.fixture
def skip_if_no_server(headless_server_available, headless_server_url):
    """Skip test if headless SpreadJS server is not available."""
    if not headless_server_available:
        pytest.skip(f"Headless SpreadJS server not available at {headless_server_url}")


@pytest.fixture(scope="session")
def fixtures_dir():
    """Path to test fixtures directory."""
    return FIXTURES_DIR


@pytest.fixture
def golden_file(fixtures_dir):
    """Factory fixture to get golden.xlsx for a specific task from local fixtures."""

    def _get_golden(task_name: str) -> Path:
        golden = fixtures_dir / f"{task_name}_golden.xlsx"
        if not golden.exists():
            pytest.skip(f"Golden file not found: {golden}")
        return golden

    return _get_golden


@pytest.fixture
def init_file(fixtures_dir):
    """Factory fixture to get init.xlsx for a specific task from local fixtures."""

    def _get_init(task_name: str) -> Path:
        init = fixtures_dir / f"{task_name}_init.xlsx"
        if not init.exists():
            pytest.skip(f"Init file not found: {init}")
        return init

    return _get_init
