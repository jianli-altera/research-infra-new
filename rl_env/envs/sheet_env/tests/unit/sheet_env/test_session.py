"""Tests for SessionMixin."""

import pytest
from unittest.mock import AsyncMock, patch

from sheet_env_sdk import SpreadsheetEnv
from sheet_env_sdk.exceptions import SessionError
from sheet_env_sdk.models import SessionInfo


class TestSessionMixin:
    """Tests for SessionMixin methods."""

    @pytest.mark.asyncio
    async def test_start_session_success(self, test_config):
        """Should create session and wait for ready."""
        env = SpreadsheetEnv(
            initial_file_path="test.xlsx",
            config=test_config,
        )

        # Mock session client methods
        env.session_client.create_session = AsyncMock(
            return_value={
                "session_id": env.session_id,
                "status": "creating",
            }
        )
        env.session_client.wait_for_ready = AsyncMock(return_value=True)

        result = await env.start_session()

        assert result is True
        assert env._session_ready is True
        env.session_client.create_session.assert_called_once()
        env.session_client.wait_for_ready.assert_called_once()

    @pytest.mark.asyncio
    async def test_start_session_with_http_url(self, test_config):
        """Should use HTTP URL directly without benchmark client."""
        env = SpreadsheetEnv(
            initial_file_path="https://example.com/file.xlsx",
            config=test_config,
        )

        env.session_client.create_session = AsyncMock(
            return_value={"session_id": env.session_id}
        )
        env.session_client.wait_for_ready = AsyncMock(return_value=True)

        await env.start_session()

        # Should pass URL directly
        call_kwargs = env.session_client.create_session.call_args[1]
        assert call_kwargs["init_file_url"] == "https://example.com/file.xlsx"

    @pytest.mark.asyncio
    async def test_start_session_with_relative_path(self, test_config):
        """Should get file URL from benchmark client for relative paths."""
        env = SpreadsheetEnv(
            initial_file_path="relative/path.xlsx",
            config=test_config,
        )

        env.benchmark_client.get_file_url = lambda path: f"https://files.example.com/{path}"
        env.session_client.create_session = AsyncMock(
            return_value={"session_id": env.session_id}
        )
        env.session_client.wait_for_ready = AsyncMock(return_value=True)

        await env.start_session()

        call_kwargs = env.session_client.create_session.call_args[1]
        assert call_kwargs["init_file_url"] == "https://files.example.com/relative/path.xlsx"

    @pytest.mark.asyncio
    async def test_start_session_stores_tunnel_url(self, test_config):
        """Should store tunnel_url if returned."""
        env = SpreadsheetEnv(config=test_config)

        env.session_client.create_session = AsyncMock(
            return_value={
                "session_id": env.session_id,
                "tunnel_url": "https://tunnel.example.com",
            }
        )
        env.session_client.wait_for_ready = AsyncMock(return_value=True)

        await env.start_session()

        assert env.tunnel_url == "https://tunnel.example.com"

    @pytest.mark.asyncio
    async def test_start_session_updates_agent_client_url(self, test_config):
        """Should update agent client base URL if proxy URL returned."""
        env = SpreadsheetEnv(config=test_config)

        env.session_client.create_session = AsyncMock(
            return_value={
                "session_id": env.session_id,
                "agent_url": "https://proxy-agent.example.com",
            }
        )
        env.session_client.wait_for_ready = AsyncMock(return_value=True)

        await env.start_session()

        assert env.agent_client.base_url == "https://proxy-agent.example.com"

    @pytest.mark.asyncio
    async def test_start_session_timeout_not_ready(self, test_config):
        """Should return False if session doesn't become ready."""
        env = SpreadsheetEnv(config=test_config)

        env.session_client.create_session = AsyncMock(
            return_value={"session_id": env.session_id}
        )
        env.session_client.wait_for_ready = AsyncMock(return_value=False)

        result = await env.start_session(timeout_seconds=10)

        assert result is False
        assert env._session_ready is False

    @pytest.mark.asyncio
    async def test_start_session_skip_wait_with_zero_timeout(self, test_config):
        """Should skip waiting if timeout is 0."""
        env = SpreadsheetEnv(config=test_config)

        env.session_client.create_session = AsyncMock(
            return_value={"session_id": env.session_id}
        )
        env.session_client.wait_for_ready = AsyncMock()

        result = await env.start_session(timeout_seconds=0)

        assert result is True
        env.session_client.wait_for_ready.assert_not_called()

    @pytest.mark.asyncio
    async def test_start_session_creation_failure(self, test_config):
        """Should raise SessionError on creation failure."""
        env = SpreadsheetEnv(config=test_config)

        env.session_client.create_session = AsyncMock(
            side_effect=Exception("Network error")
        )

        with pytest.raises(SessionError, match="Failed to start session"):
            await env.start_session()

    @pytest.mark.asyncio
    async def test_start_session_with_vm_id(self, test_config):
        """Should pass vm_id to create_session."""
        env = SpreadsheetEnv(config=test_config)

        env.session_client.create_session = AsyncMock(
            return_value={"session_id": env.session_id}
        )
        env.session_client.wait_for_ready = AsyncMock(return_value=True)

        await env.start_session(vm_id="vm-123")

        call_kwargs = env.session_client.create_session.call_args[1]
        assert call_kwargs["vm_id"] == "vm-123"

    @pytest.mark.asyncio
    async def test_setup_delegates_to_start_session(self, test_config):
        """Setup should delegate to start_session."""
        env = SpreadsheetEnv(config=test_config)

        env.session_client.create_session = AsyncMock(
            return_value={"session_id": env.session_id}
        )
        env.session_client.wait_for_ready = AsyncMock(return_value=True)

        result = await env.setup(timeout_seconds=60, poll_seconds=2.0)

        assert result is True
        env.session_client.wait_for_ready.assert_called_once()

    @pytest.mark.asyncio
    async def test_stop_session_success(self, test_config):
        """Should stop session successfully."""
        env = SpreadsheetEnv(config=test_config)
        env._session_ready = True

        env.session_client.delete_session = AsyncMock(return_value=True)

        result = await env.stop_session()

        assert result.content.status == "SUCCESS"
        assert result.is_success
        assert env._session_ready is False
        env.session_client.delete_session.assert_called_once_with(env.session_id)

    @pytest.mark.asyncio
    async def test_stop_session_failure(self, test_config):
        """Should handle stop session failure."""
        env = SpreadsheetEnv(config=test_config)
        env._session_ready = True

        env.session_client.delete_session = AsyncMock(return_value=False)

        result = await env.stop_session()

        assert result.content.status == "ERROR"
        assert result.is_error
        assert "Failed to delete session" in result.content.detail

    @pytest.mark.asyncio
    async def test_stop_session_exception(self, test_config):
        """Should handle exceptions during stop."""
        env = SpreadsheetEnv(config=test_config)

        env.session_client.delete_session = AsyncMock(
            side_effect=Exception("Network error")
        )

        result = await env.stop_session()

        assert result.content.status == "ERROR"
        assert result.is_error
        assert "Network error" in result.content.detail

    @pytest.mark.asyncio
    async def test_teardown_is_alias_for_stop(self, test_config):
        """Teardown should be alias for stop_session."""
        env = SpreadsheetEnv(config=test_config)

        env.session_client.delete_session = AsyncMock(return_value=True)

        result = await env.teardown()

        assert result.content.status == "SUCCESS"
        assert result.is_success
        env.session_client.delete_session.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_session_success(self, test_config):
        """Should get session details."""
        env = SpreadsheetEnv(config=test_config)

        session_info = SessionInfo(
            session_id=env.session_id,
            status="ready",
            spreadsheet_type="spreadjs",
        )
        env.session_client.get_session = AsyncMock(return_value=session_info)

        result = await env.get_session()

        assert result is not None
        assert result["session_id"] == env.session_id
        assert result["status"] == "ready"

    @pytest.mark.asyncio
    async def test_get_session_not_found(self, test_config):
        """Should return None if session not found."""
        env = SpreadsheetEnv(config=test_config)

        env.session_client.get_session = AsyncMock(return_value=None)

        result = await env.get_session()

        assert result is None
