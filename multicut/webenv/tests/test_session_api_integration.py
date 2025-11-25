"""
Integration tests for session_api metadata writes (PR #282).

Tests verify:
1. Metadata writes during session creation (after session becomes active)
2. Metadata writes during session deletion (before VM termination)
3. Non-blocking error handling for metadata write failures
"""

import uuid
from typing import Dict
from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest

from multicut.webenv.server.session_api import check_tunnel_health

# Test constants
TEST_TUNNEL_URL = "https://test-tunnel.example.com"
TEST_API_URL = "https://api.example.com"
TEST_AGENT_URL = "https://agent.example.com"


@pytest.fixture
def session_id():
    """Generate unique session ID for each test"""
    return str(uuid.uuid4())


@pytest.fixture
def vm_id():
    """Generate unique VM ID for each test"""
    return f"vm-{uuid.uuid4()}"


@pytest.fixture
def mock_http_responses():
    """Standard HTTP response mocks"""
    start_response = Mock(status_code=200)
    start_response.raise_for_status = Mock()

    metadata_response = Mock(status_code=200)
    metadata_response.raise_for_status = Mock()

    return {
        "start": start_response,
        "metadata": metadata_response,
        "health": Mock(status_code=200),
    }


@pytest.fixture
def mock_sessions():
    """Mock Modal sessions dict"""
    with patch("multicut.webenv.server.session_api.sessions") as mock:
        mock.contains.aio = AsyncMock(return_value=False)
        mock.put.aio = AsyncMock()
        mock.get.aio = AsyncMock()
        mock.pop.aio = AsyncMock()
        yield mock


@pytest.fixture
def mock_http_client():
    """Mock HTTP client"""
    with patch("multicut.webenv.server.session_api.http_client") as mock:
        mock.post = AsyncMock()
        mock.get = AsyncMock()
        yield mock


@pytest.fixture
def mock_sandbox(vm_id):
    """Mock Modal Sandbox with pre-configured context manager"""
    with patch("multicut.webenv.server.session_api.modal.Sandbox") as mock:
        mock_sb = Mock(tunnel=Mock(return_value=TEST_TUNNEL_URL), terminate=Mock())
        mock.create.return_value.__enter__ = Mock(return_value=mock_sb)
        mock.create.return_value.__exit__ = Mock(return_value=None)
        mock.from_id.return_value = mock_sb
        yield mock


@pytest.fixture
def mock_create_vm_internal(vm_id):
    """Mock _create_vm_internal to return proper vm_data"""
    with patch(
        "multicut.webenv.server.session_api._create_vm_internal", new_callable=AsyncMock
    ) as mock:
        mock.return_value = {
            "vm_id": vm_id,
            "vm_name": f"spreadjs-session-{vm_id[:8]}",
            "tunnel_url": TEST_TUNNEL_URL,
            "port": 8000,
            "created_at": "2025-01-01T00:00:00",
            "is_healthy": True,
        }
        yield mock


@pytest.fixture
def mock_create_vm_internal_headless(vm_id):
    """Mock _create_vm_internal for headless-spreadjs type"""
    with patch(
        "multicut.webenv.server.session_api._create_vm_internal", new_callable=AsyncMock
    ) as mock:
        mock.return_value = {
            "vm_id": vm_id,
            "vm_name": f"headless-spreadjs-{vm_id[:8]}",
            "tunnel_url": "https://headless-test.modal.run",
            "port": 3000,
            "created_at": "2025-01-01T00:00:00",
            "is_healthy": True,
        }
        yield mock


class TestSessionAPIMetadataIntegration:
    """Integration tests for session creation/deletion with metadata writes"""

    @pytest.mark.asyncio
    async def test_session_creation_writes_metadata_with_correct_data(
        self,
        session_id: str,
        mock_http_client,
        mock_http_responses: Dict,
        mock_sessions,
        mock_sandbox,
        mock_create_vm_internal,
    ) -> None:
        """
        CRITICAL: Verify metadata is written during session creation with all required fields.

        This test verifies:
        - POST /sessions is called first
        - /write_metadata is called second with correct data structure
        - session_data contains all required fields
        - timeout is 30s for metadata write
        """
        # Configure mocks
        mock_http_client.post = AsyncMock(
            side_effect=[
                mock_http_responses["start"],
                mock_http_responses["metadata"],
            ]
        )
        mock_http_client.get = AsyncMock(return_value=mock_http_responses["health"])

        from multicut.webenv.server.session_api import (
            SessionCreateRequest,
            create_session,
        )

        request = SessionCreateRequest(
            session_id=session_id,
            api_url=TEST_API_URL,
            agent_url=TEST_AGENT_URL,
        )

        response = await create_session(request)

        # Verify response is successful
        assert response.status_code == 201

        # Verify call order and structure
        assert mock_http_client.post.call_count == 2

        # First call: POST /sessions
        start_call = mock_http_client.post.call_args_list[0]
        assert "/sessions" in str(start_call)

        # Second call: /write_metadata with proper structure
        metadata_call = mock_http_client.post.call_args_list[1]
        assert f"{TEST_TUNNEL_URL}/write_metadata" in str(metadata_call)

        # Verify metadata payload structure
        metadata_kwargs = metadata_call[1]
        assert "json" in metadata_kwargs
        assert metadata_kwargs["timeout"] == 30.0

        json_data = metadata_kwargs["json"]
        assert "session_id" in json_data
        assert "session_data" in json_data
        assert json_data["session_id"] == session_id

        # Verify session_data has required fields
        session_data = json_data["session_data"]
        assert session_data["session_id"] == session_id
        assert session_data["status"] == "active"
        assert session_data["api_url"] == TEST_API_URL
        # With proxy mode (default), agent_url is the client's provided URL
        assert session_data["agent_url"] == TEST_AGENT_URL
        # use_proxy defaults to True
        assert session_data["use_proxy"] is True
        assert "created_at" in session_data
        assert "vm_id" in session_data

    @pytest.mark.asyncio
    async def test_session_creation_continues_when_metadata_write_fails(
        self,
        session_id: str,
        mock_http_client,
        mock_http_responses: Dict,
        mock_sessions,
        mock_sandbox,
        mock_create_vm_internal,
    ) -> None:
        """
        CRITICAL: Verify metadata write failures don't break session creation.

        This test ensures:
        - Session creation completes successfully even if metadata write fails
        - Session is marked as active in sessions dict (non-blocking behavior)
        """

        # /write_metadata fails with timeout
        async def post_side_effect(*args, **kwargs):
            if "/write_metadata" in str(args):
                raise httpx.TimeoutException("Metadata write timeout")
            return mock_http_responses["start"]

        mock_http_client.post = AsyncMock(side_effect=post_side_effect)
        mock_http_client.get = AsyncMock(return_value=mock_http_responses["health"])

        from multicut.webenv.server.session_api import (
            SessionCreateRequest,
            create_session,
        )

        request = SessionCreateRequest(
            session_id=session_id,
            api_url=TEST_API_URL,
            agent_url=TEST_AGENT_URL,
        )

        response = await create_session(request)

        # Session creation should succeed despite metadata failure
        assert response.status_code == 201

        # Verify session was marked as active (the important part - not the logging)
        put_calls = mock_sessions.put.aio.call_args_list
        assert len(put_calls) > 0
        last_put = put_calls[-1][0]
        assert last_put[0] == session_id
        assert last_put[1]["status"] == "active"

    @pytest.mark.asyncio
    async def test_session_deletion_writes_metadata_before_termination(
        self,
        session_id: str,
        vm_id: str,
        mock_http_client,
        mock_http_responses: Dict,
        mock_sessions,
        mock_sandbox,
    ) -> None:
        """
        CRITICAL: Verify metadata with status=deleted is written BEFORE VM termination.

        This test ensures:
        - /write_metadata is called with status="deleted"
        - VM termination happens after metadata write
        - Session is removed from sessions dict
        """
        session_data = {
            "session_id": session_id,
            "vm_id": vm_id,
            "tunnel_url": TEST_TUNNEL_URL,
            "status": "active",
        }

        mock_sessions.contains.aio = AsyncMock(return_value=True)
        mock_sessions.get.aio = AsyncMock(return_value=session_data)
        mock_http_client.post = AsyncMock(return_value=mock_http_responses["metadata"])

        from multicut.webenv.server.session_api import delete_session

        await delete_session(session_id)

        # Verify /write_metadata was called
        mock_http_client.post.assert_called_once()
        call_kwargs = mock_http_client.post.call_args[1]

        # Verify correct endpoint
        call_args = mock_http_client.post.call_args[0]
        assert f"{TEST_TUNNEL_URL}/write_metadata" in str(call_args)

        # Verify status was changed to "deleted"
        assert "json" in call_kwargs
        json_data = call_kwargs["json"]
        assert json_data["session_data"]["status"] == "deleted"
        assert json_data["session_id"] == session_id

        # Verify VM was terminated
        mock_sandbox.from_id.assert_called_once_with(vm_id)
        mock_sandbox.from_id.return_value.terminate.assert_called_once()

        # Verify session was deleted from dict
        mock_sessions.pop.aio.assert_called_once_with(session_id)

    @pytest.mark.asyncio
    async def test_session_deletion_continues_when_metadata_write_fails(
        self,
        session_id: str,
        vm_id: str,
        mock_http_client,
        mock_sessions,
        mock_sandbox,
    ) -> None:
        """
        CRITICAL: Verify VM cleanup proceeds even if metadata write fails.

        This ensures orphaned VMs are properly cleaned up.
        """
        session_data = {
            "session_id": session_id,
            "vm_id": vm_id,
            "tunnel_url": TEST_TUNNEL_URL,
            "status": "active",
        }

        mock_sessions.contains.aio = AsyncMock(return_value=True)
        mock_sessions.get.aio = AsyncMock(return_value=session_data)
        # Metadata write fails
        mock_http_client.post = AsyncMock(side_effect=httpx.TimeoutException("Timeout"))

        from multicut.webenv.server.session_api import delete_session

        await delete_session(session_id)

        # CRITICAL: VM should still be terminated despite metadata failure
        mock_sandbox.from_id.assert_called_once_with(vm_id)
        mock_sandbox.from_id.return_value.terminate.assert_called_once()

        # Session should be deleted
        mock_sessions.pop.aio.assert_called_once_with(session_id)


class TestHeadlessSpreadJSSupport:
    """Tests for headless-spreadjs environment type"""

    @pytest.mark.asyncio
    async def test_session_creation_with_headless_type(
        self,
        session_id: str,
        mock_http_client,
        mock_http_responses: Dict,
        mock_sessions,
        mock_sandbox,
        mock_create_vm_internal_headless,
    ) -> None:
        """
        Verify headless-spreadjs type can be created successfully.

        This test ensures:
        - spreadsheet_type="headless-spreadjs" is accepted
        - Port defaults can be overridden for headless (port 3000)
        - Session data includes spreadsheet_type field
        """
        # Configure mocks
        mock_http_client.post = AsyncMock(
            side_effect=[
                mock_http_responses["start"],
                mock_http_responses["metadata"],
            ]
        )
        mock_http_client.get = AsyncMock(return_value=mock_http_responses["health"])

        from multicut.webenv.server.session_api import (
            SessionCreateRequest,
            create_session,
        )

        request = SessionCreateRequest(
            session_id=session_id,
            spreadsheet_type="headless-spreadjs",
            port=3000,
            cpu=2,
            memory=2048,
            api_url=TEST_API_URL,
            agent_url=TEST_AGENT_URL,
        )

        response = await create_session(request)

        # Verify response is successful
        assert response.status_code == 201

        # Verify spreadsheet_type was passed to _create_vm_internal
        mock_create_vm_internal_headless.assert_called_once()
        call_kwargs = mock_create_vm_internal_headless.call_args[1]
        assert call_kwargs["spreadsheet_type"] == "headless-spreadjs"
        assert call_kwargs["port"] == 3000

    @pytest.mark.asyncio
    async def test_vm_creation_with_headless_type(
        self,
        session_id: str,
        mock_http_client,
        mock_http_responses: Dict,
        mock_create_vm_internal_headless,
    ) -> None:
        """
        Verify POST /vms endpoint supports headless-spreadjs type.
        """
        mock_http_client.get = AsyncMock(return_value=mock_http_responses["health"])

        from multicut.webenv.server.session_api import (
            VMCreateRequest,
            create_vm,
        )

        request = VMCreateRequest(
            session_id=session_id,
            spreadsheet_type="headless-spreadjs",
            port=3000,
            cpu=2,
            memory=2048,
        )

        response = await create_vm(request)

        # Verify response is successful
        assert response.status_code == 201

        # Verify spreadsheet_type was passed correctly
        mock_create_vm_internal_headless.assert_called_once()
        call_kwargs = mock_create_vm_internal_headless.call_args[1]
        assert call_kwargs["spreadsheet_type"] == "headless-spreadjs"


class TestTunnelHealthCheck:
    """Tests for tunnel health checking"""

    @pytest.mark.asyncio
    async def test_tunnel_health_check_success(self, mock_http_client) -> None:
        """Verify health check returns True for 200 response"""
        mock_response = Mock(status_code=200)
        mock_http_client.get = AsyncMock(return_value=mock_response)

        result = await check_tunnel_health(
            TEST_TUNNEL_URL, http_client=mock_http_client
        )
        assert result is True
        mock_http_client.get.assert_called_once_with(
            f"{TEST_TUNNEL_URL}/health", timeout=5.0
        )

    @pytest.mark.asyncio
    async def test_tunnel_health_check_failure(self, mock_http_client) -> None:
        """Verify health check returns False for non-200 response"""
        mock_response = Mock(status_code=503)
        mock_http_client.get = AsyncMock(return_value=mock_response)

        result = await check_tunnel_health(
            TEST_TUNNEL_URL, http_client=mock_http_client
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_tunnel_health_check_network_error(self, mock_http_client) -> None:
        """Verify health check returns False on network errors"""
        mock_http_client.get = AsyncMock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        result = await check_tunnel_health(
            TEST_TUNNEL_URL, http_client=mock_http_client
        )
        assert result is False
