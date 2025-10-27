"""Tests for SpreadsheetEnv."""

import pytest
from sheet_env_sdk import SpreadsheetEnv, Config
from sheet_env_sdk.exceptions import ExecutionError


class TestSpreadsheetEnv:
    """Tests for SpreadsheetEnv."""

    def test_env_initialization(self, test_config):
        """Should initialize with config."""
        env = SpreadsheetEnv(
            initial_file_path="test.xlsx",
            config=test_config,
        )

        assert env.session_id.startswith("env-")
        assert env.initial_file_path == "test.xlsx"
        assert env.config == test_config

    def test_env_initialization_with_legacy_params(self):
        """Should support legacy initialization parameters."""
        env = SpreadsheetEnv(
            initial_file_path="test.xlsx",
            bearer_token="legacy-token",
            timeout_seconds=120,
        )

        assert env.config.bearer_token == "legacy-token"
        assert env.config.default_timeout == 120.0

    def test_env_auto_generates_session_id(self, test_config):
        """Should auto-generate session_id if not provided."""
        env1 = SpreadsheetEnv(config=test_config)
        env2 = SpreadsheetEnv(config=test_config)

        assert env1.session_id != env2.session_id
        assert env1.session_id.startswith("env-")

    def test_env_uses_provided_session_id(self, test_config):
        """Should use provided session_id."""
        env = SpreadsheetEnv(
            config=test_config,
            session_id="custom-session-123",
        )

        assert env.session_id == "custom-session-123"

    def test_tool_call_sequence_read_only(self, test_config):
        """Should provide read-only access to tool_call_sequence."""
        env = SpreadsheetEnv(config=test_config)

        # Should return a copy
        sequence = env.tool_call_sequence
        assert sequence == []

        # Modifying the copy should not affect internal state
        sequence.append("test")
        assert env.tool_call_sequence == []

    @pytest.mark.asyncio
    async def test_env_context_manager(self, test_config):
        """Should work as async context manager."""
        async with SpreadsheetEnv(config=test_config) as env:
            assert env.session_id
            assert isinstance(env, SpreadsheetEnv)

    @pytest.mark.asyncio
    async def test_env_close(self, test_config):
        """Should close all clients."""
        env = SpreadsheetEnv(config=test_config)
        await env.close()
        # Clients should be closed

    def test_env_spreadsheet_type_default(self, test_config):
        """Should default to spreadjs."""
        env = SpreadsheetEnv(config=test_config)
        assert env.spreadsheet_type == "spreadjs"

    def test_env_spreadsheet_type_custom(self, test_config):
        """Should accept custom spreadsheet type."""
        env = SpreadsheetEnv(
            config=test_config,
            spreadsheet_type="excel",
        )
        assert env.spreadsheet_type == "excel"

    def test_env_use_proxy_default(self, test_config):
        """Should default to use_proxy=True."""
        env = SpreadsheetEnv(config=test_config)
        assert env.use_proxy is True

    def test_env_use_proxy_custom(self, test_config):
        """Should accept custom use_proxy."""
        env = SpreadsheetEnv(
            config=test_config,
            use_proxy=False,
        )
        assert env.use_proxy is False

    @pytest.mark.asyncio
    async def test_get_checkpoint_requires_id_for_excel(self, test_config):
        """Should require checkpoint_id for Excel."""
        env = SpreadsheetEnv(
            config=test_config,
            spreadsheet_type="excel",
        )

        with pytest.raises(ExecutionError, match="checkpoint_id is required"):
            await env.get_checkpoint(None)

    def test_env_clients_initialized(self, test_config):
        """Should initialize all clients."""
        env = SpreadsheetEnv(config=test_config)

        assert env.session_client is not None
        assert env.agent_client is not None
        assert env.benchmark_client is not None
        assert env.verification_client is not None

    def test_env_clients_use_config_urls(self, test_config):
        """Should use URLs from config."""
        env = SpreadsheetEnv(config=test_config)

        # Base URL strips trailing slash, so compare without it
        assert env.session_client.base_url == "https://test-session.example.com"
        assert env.agent_client.base_url == "https://test-agent.example.com"
        assert env.benchmark_client.base_url == "https://test-benchmark.example.com"
        assert env.verification_client.base_url == "https://test-verification.example.com"
