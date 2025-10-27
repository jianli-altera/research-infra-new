"""Tests for SheetSessionClient."""

import pytest
import respx
from httpx import Response

from sheet_env_sdk.clients import SheetSessionClient
from sheet_env_sdk.exceptions import SessionError
from sheet_env_sdk.models import SessionInfo


@pytest.fixture
def session_client():
    """Create a SheetSessionClient for testing."""
    return SheetSessionClient(
        base_url="https://test-session.example.com",
        bearer_token="test-token",
    )


class TestSheetSessionClient:
    """Tests for SheetSessionClient."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_session_success(self, session_client):
        """Should create a new session."""
        respx.post("https://test-session.example.com/sessions").mock(
            return_value=Response(
                200,
                json={
                    "session_id": "session-123",
                    "status": "starting",
                    "is_alive": False,
                    "vm_id": "vm-456",
                    "tunnel_url": "https://tunnel.example.com",
                    "agent_url": "https://agent.example.com",
                },
            )
        )

        result = await session_client.create_session(
            session_id="session-123",
            spreadsheet_type="spreadjs",
            api_url="https://api.example.com",
            agent_url="https://agent.example.com",
        )

        assert result["session_id"] == "session-123"
        assert result["vm_id"] == "vm-456"
        assert "tunnel_url" in result

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_session_with_init_file(self, session_client):
        """Should include init_file_url in request."""
        route = respx.post("https://test-session.example.com/sessions").mock(
            return_value=Response(
                200,
                json={"session_id": "session-123", "status": "starting", "is_alive": False},
            )
        )

        await session_client.create_session(
            session_id="session-123",
            spreadsheet_type="spreadjs",
            init_file_url="https://files.example.com/file.xlsx",
            api_url="https://api.example.com",
            agent_url="https://agent.example.com",
        )

        # Verify init_file_url was sent
        assert route.called
        call = route.calls.last
        request_data = call.request.content
        assert b"init_file_url" in request_data

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_session_failure(self, session_client):
        """Should raise SessionError on failure."""
        respx.post("https://test-session.example.com/sessions").mock(
            return_value=Response(500, json={"error": "Internal error"})
        )

        with pytest.raises(SessionError, match="Failed to create session"):
            await session_client.create_session(
                session_id="session-123",
                spreadsheet_type="spreadjs",
                api_url="https://api.example.com",
                agent_url="https://agent.example.com",
            )

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_session_success(self, session_client):
        """Should get session details."""
        respx.get("https://test-session.example.com/sessions/session-123").mock(
            return_value=Response(
                200,
                json={
                    "session_id": "session-123",
                    "status": "active",
                    "is_alive": True,
                    "vm_id": "vm-456",
                },
            )
        )

        session = await session_client.get_session("session-123")

        assert isinstance(session, SessionInfo)
        assert session.session_id == "session-123"
        assert session.is_ready is True  # active and alive

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_session_not_found(self, session_client):
        """Should return None for missing session."""
        respx.get("https://test-session.example.com/sessions/missing").mock(
            return_value=Response(404)
        )

        session = await session_client.get_session("missing")

        assert session is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_delete_session_success(self, session_client):
        """Should delete session."""
        respx.delete("https://test-session.example.com/sessions/session-123").mock(
            return_value=Response(200, json={"status": "deleted"})
        )

        result = await session_client.delete_session("session-123")

        assert result is True

    @pytest.mark.asyncio
    @respx.mock
    async def test_delete_session_failure(self, session_client):
        """Should return False on delete failure."""
        respx.delete("https://test-session.example.com/sessions/session-123").mock(
            return_value=Response(500)
        )

        result = await session_client.delete_session("session-123")

        assert result is False

    @pytest.mark.asyncio
    @respx.mock
    async def test_wait_for_ready_success(self, session_client):
        """Should wait for session to become ready."""
        # First call: not ready, second call: ready
        route = respx.get("https://test-session.example.com/sessions/session-123").mock(
            side_effect=[
                Response(
                    200,
                    json={
                        "session_id": "session-123",
                        "status": "starting",
                        "is_alive": False,
                    },
                ),
                Response(
                    200,
                    json={
                        "session_id": "session-123",
                        "status": "active",
                        "is_alive": True,
                    },
                ),
            ]
        )

        ready = await session_client.wait_for_ready(
            "session-123",
            timeout_seconds=10,
            poll_interval=0.1,
        )

        assert ready is True
        assert route.call_count == 2

    @pytest.mark.asyncio
    @respx.mock
    async def test_wait_for_ready_timeout(self, session_client):
        """Should timeout if session never becomes ready."""
        respx.get("https://test-session.example.com/sessions/session-123").mock(
            return_value=Response(
                200,
                json={
                    "session_id": "session-123",
                    "status": "starting",
                    "is_alive": False,
                },
            )
        )

        ready = await session_client.wait_for_ready(
            "session-123",
            timeout_seconds=1,
            poll_interval=0.1,
        )

        assert ready is False

    @pytest.mark.asyncio
    @respx.mock
    async def test_wait_for_ready_session_not_found(self, session_client):
        """Should raise SessionError if session not found."""
        respx.get("https://test-session.example.com/sessions/missing").mock(
            return_value=Response(404)
        )

        with pytest.raises(SessionError, match="not found"):
            await session_client.wait_for_ready("missing", timeout_seconds=5)

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_checkpoint_with_proxy(self, session_client):
        """Should download checkpoint via proxy."""
        checkpoint_data = b"checkpoint content"
        respx.post(
            "https://test-session.example.com/sessions/session-123/download_checkpoint"
        ).mock(return_value=Response(200, content=checkpoint_data))

        result = await session_client.get_checkpoint("session-123", use_proxy=True)

        assert result == checkpoint_data

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_checkpoint_failure(self, session_client):
        """Should return None on checkpoint download failure."""
        respx.post(
            "https://test-session.example.com/sessions/session-123/download_checkpoint"
        ).mock(return_value=Response(500))

        result = await session_client.get_checkpoint("session-123", use_proxy=True)

        assert result is None
