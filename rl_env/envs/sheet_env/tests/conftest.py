"""Pytest configuration and fixtures for Sheet Environment SDK tests."""

import pytest

from sheet_env_sdk.config import Config


@pytest.fixture
def test_config():
    """Test configuration with safe defaults."""
    return Config(
        bearer_token="test-token",
        session_url="https://test-session.example.com",
        agent_url="https://test-agent.example.com",
        benchmark_url="https://test-benchmark.example.com",
        verification_url="https://test-verification.example.com",
        api_url="https://test-api.example.com",
    )


@pytest.fixture
def mock_task_response():
    """Mock task definition response."""
    return {
        "user_query": "Test task query",
        "initial_file": "/test/file.xlsx",
        "file_uploads": ["file1.csv", "file2.txt"],
    }


@pytest.fixture
def mock_session_response():
    """Mock session creation response."""
    return {
        "session_id": "test-session-123",
        "status": "active",
        "is_alive": True,
        "tunnel_url": "https://tunnel.example.com",
        "agent_url": "https://agent.example.com",
        "vm_id": "vm-test-456",
    }


@pytest.fixture
def mock_verification_response():
    """Mock verification response."""
    return {
        "score": 0.95,
        "verification_type": "exact_match",
        "success": True,
        "error": None,
    }


@pytest.fixture
def mock_tool_result():
    """Mock tool execution result."""
    return {
        "content": {
            "status": "SUCCESS",
            "detail": "Execution completed",
            "logs": ["Log line 1", "Log line 2"],
            "details": "Additional details",
        },
        "artifact": {"checkpoint_id": "call_123"},
    }
