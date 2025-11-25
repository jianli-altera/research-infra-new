"""Tests for factory functions."""

import pytest
from unittest.mock import AsyncMock, patch

from sheet_env_sdk import Config
from sheet_env_sdk.models import TaskDefinition
from sheet_env_sdk.v0 import SpreadsheetEnv, from_task, get_task_info


@pytest.fixture
def sample_task_def():
    """Fixture providing a sample task definition."""
    return TaskDefinition(
        user_query="Test query",
        initial_file="test.xlsx",
        file_uploads=["test.xlsx"],
    )


@pytest.fixture
def mock_benchmark_client(sample_task_def):
    """Fixture that mocks BenchmarkClient to return sample_task_def."""
    with patch("sheet_env_sdk.v0.factory.BenchmarkClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client.get_task_definition = AsyncMock(return_value=sample_task_def)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_class.return_value = mock_client
        yield mock_client_class, mock_client


class TestFromTask:
    """Tests for from_task factory function."""

    @pytest.mark.asyncio
    async def test_from_task_success(self, test_config, sample_task_def, mock_benchmark_client):
        """Should create SpreadsheetEnv from task ID."""
        env, returned_task = await from_task("task-123", config=test_config)

        assert isinstance(env, SpreadsheetEnv)
        assert env.initial_file_path == "test.xlsx"
        assert returned_task == sample_task_def
        assert env.session_id.startswith("env-")

    @pytest.mark.asyncio
    async def test_from_task_with_custom_session_id(self, test_config, mock_benchmark_client):
        """Should use custom session ID."""
        env, _ = await from_task(
            "task-123",
            config=test_config,
            session_id="custom-session",
        )

        assert env.session_id == "custom-session"

    @pytest.mark.asyncio
    async def test_from_task_with_legacy_params(self, mock_benchmark_client):
        """Should support legacy parameters."""
        env, _ = await from_task(
            "task-123",
            bearer_token="legacy-token",
            timeout_seconds=60,
        )

        assert env.config.bearer_token == "legacy-token"
        assert env.config.default_timeout == 60.0

    @pytest.mark.asyncio
    async def test_from_task_with_spreadsheet_type(self, test_config, mock_benchmark_client):
        """Should set spreadsheet type."""
        env, _ = await from_task(
            "task-123",
            config=test_config,
            spreadsheet_type="excel",
        )

        assert env.spreadsheet_type == "excel"

    @pytest.mark.asyncio
    async def test_from_task_with_use_proxy_false(self, test_config, mock_benchmark_client):
        """Should set use_proxy flag."""
        env, _ = await from_task(
            "task-123",
            config=test_config,
            use_proxy=False,
        )

        assert env.use_proxy is False


class TestGetTaskInfo:
    """Tests for get_task_info helper function."""

    @pytest.mark.asyncio
    async def test_get_task_info_success(self, test_config, sample_task_def, mock_benchmark_client):
        """Should fetch task definition."""
        mock_client_class, mock_client = mock_benchmark_client
        result = await get_task_info("task-123", config=test_config)

        assert result == sample_task_def
        mock_client.get_task_definition.assert_called_once_with("task-123")

    @pytest.mark.asyncio
    async def test_get_task_info_with_legacy_params(self, sample_task_def, mock_benchmark_client):
        """Should support legacy parameters."""
        mock_client_class, mock_client = mock_benchmark_client
        result = await get_task_info(
            "task-123",
            bearer_token="legacy-token",
            benchmark_base_url="https://benchmark.example.com",
            timeout_seconds=30,
        )

        assert result == sample_task_def
        # Verify BenchmarkClient was created with legacy params
        call_kwargs = mock_client_class.call_args[1]
        assert call_kwargs["bearer_token"] == "legacy-token"
        # Base URL has trailing slash stripped by client
        assert call_kwargs["base_url"] in [
            "https://benchmark.example.com",
            "https://benchmark.example.com/",
        ]
        assert call_kwargs["timeout"] == 30.0

    @pytest.mark.asyncio
    async def test_get_task_info_creates_default_config(
        self, sample_task_def, mock_benchmark_client
    ):
        """Should create default config if none provided."""
        mock_client_class, mock_client = mock_benchmark_client
        result = await get_task_info("task-123")

        assert result == sample_task_def
        # Should have called BenchmarkClient with some config
        assert mock_client_class.called
