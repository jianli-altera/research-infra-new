"""Fixtures for integration tests."""

import os
import uuid

import pytest

from sheet_env_sdk import Config, SpreadsheetEnv


@pytest.fixture(scope="session")
def integration_config():
    """Load real config from environment variables.

    Set these before running integration tests:
    - SHEET_ENV_BEARER_TOKEN (required)
    - TEST_TASK_ID (optional, defaults to a test task)
    """
    bearer_token = os.getenv("SHEET_ENV_BEARER_TOKEN")
    if not bearer_token:
        pytest.skip("Integration tests require SHEET_ENV_BEARER_TOKEN environment variable")

    return Config(
        bearer_token=bearer_token,
        # Override these if needed, otherwise use defaults
        session_url=os.getenv("SHEET_ENV_SESSION_URL", Config().session_url),
        agent_url=os.getenv("SHEET_ENV_AGENT_URL", Config().agent_url),
        benchmark_url=os.getenv("SHEET_ENV_BENCHMARK_URL", Config().benchmark_url),
        verification_url=os.getenv("SHEET_ENV_VERIFICATION_URL", Config().verification_url),
    )


@pytest.fixture
def test_session_id():
    """Generate unique test session ID for each test."""
    return f"test-integration-{uuid.uuid4().hex[:8]}"


@pytest.fixture
def known_test_task_id():
    """Known task ID for integration testing.

    Override with TEST_TASK_ID environment variable.
    """
    return os.getenv("TEST_TASK_ID", "Task_1")


@pytest.fixture
async def spreadsheet_env(integration_config, test_session_id):
    """Create SpreadsheetEnv instance with automatic cleanup.

    Usage:
        @pytest.mark.integration
        async def test_something(spreadsheet_env):
            await spreadsheet_env.setup()
            # ... test code ...
            # Cleanup happens automatically
    """
    env = SpreadsheetEnv(
        config=integration_config,
        session_id=test_session_id,
    )

    yield env

    # Always cleanup, even if test failed
    try:
        await env.teardown()
    except Exception:
        pass  # Ignore cleanup errors
    finally:
        await env.close()
