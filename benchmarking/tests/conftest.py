"""Shared fixtures for benchmarking tests."""

import os

import pytest

DEFAULT_BASE_URL = "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"


@pytest.fixture(scope="session")
def base_url():
    """Base URL for the benchmarking service API."""
    # Allow overriding via environment variable for CI/CD testing
    return os.environ.get("TEST_BASE_URL", DEFAULT_BASE_URL)


@pytest.fixture(scope="session")
def empty_file_path():
    """Path to the empty Excel file for testing."""
    from pathlib import Path
    return Path(__file__).parent / "data" / "empty_file.xlsx"
