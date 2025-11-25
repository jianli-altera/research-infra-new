"""
Tests for agent query endpoints (run_agent_query and agent_queries status).

Tests verify:
1. POST /sessions/{session_id}/run_agent_query submits query and returns query_id
2. GET /sessions/{session_id}/agent_queries/{query_id} returns query status
3. Session-scoped endpoints enforce session boundaries (security)
4. Proxy layer correctly forwards requests to sandbox
5. Sandbox layer validates session ownership of queries
"""

import sys
import time
import uuid
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

# Mock Modal and dependencies before any module imports that need them
sys.modules["modal"] = MagicMock()
sys.modules["multicut.agent_proxy"] = MagicMock()
sys.modules["multicut.agent_proxy.agent_routes"] = MagicMock()

# Import our modules after mocking dependencies
from multicut.webenv.server.models import AgentQueryRequest
from multicut.webenv.server.session_api import (
    run_agent_query,
    get_agent_query_status,
    session_router,
)
from multicut.webenv.server.spreadjs_env_app import app

# Test constants
TEST_TUNNEL_URL = "https://test-tunnel.example.com"
TEST_SESSION_ID = "test-session-123"
TEST_QUERY_ID = "query-abc123"


@pytest.fixture
def session_id():
    """Generate unique session ID for each test"""
    return f"test-session-{uuid.uuid4().hex[:8]}"


@pytest.fixture
def query_id():
    """Generate unique query ID for each test"""
    return str(uuid.uuid4())


@pytest.fixture
def mock_sessions():
    """Mock Modal sessions dict"""
    with patch("multicut.webenv.server.session_api.sessions") as mock:
        mock.contains.aio = AsyncMock(return_value=True)
        mock.get.aio = AsyncMock(
            return_value={
                "session_id": TEST_SESSION_ID,
                "tunnel_url": TEST_TUNNEL_URL,
                "status": "active",
            }
        )
        yield mock


@pytest.fixture
def mock_http_client():
    """Mock HTTP client for proxy layer"""
    with patch("multicut.webenv.server.session_api.http_client") as mock:
        mock.post = AsyncMock()
        mock.get = AsyncMock()
        yield mock


@pytest.fixture
def mock_agent_queries():
    """Mock agent_queries dict for sandbox layer"""
    with patch("multicut.webenv.server.spreadjs_env_app.agent_queries") as mock:
        yield mock


class TestProxyLayerRunAgentQuery:
    """Test POST /sessions/{session_id}/run_agent_query endpoint (proxy layer)"""

    @pytest.mark.asyncio
    async def test_run_agent_query_forwards_to_sandbox(
        self, session_id, mock_sessions, mock_http_client
    ):
        """Test that run_agent_query forwards request to sandbox"""
        # Mock sandbox response
        mock_http_client.post.return_value = Mock(
            status_code=200,
            json=lambda: {
                "success": True,
                "queryId": TEST_QUERY_ID,
                "message": f"Query started. Use /sessions/{session_id}/agent_queries/{TEST_QUERY_ID} to check progress.",
            },
        )
        mock_http_client.post.return_value.raise_for_status = Mock()

        # Create request
        request = AgentQueryRequest(
            query="Calculate sum of A1:A10", agent_mode="action", timeout_ms=60000
        )

        # Call endpoint
        response = await run_agent_query(session_id, request)

        # Verify HTTP client was called with correct URL
        mock_http_client.post.assert_called_once()
        call_args = mock_http_client.post.call_args
        assert (
            call_args[0][0]
            == f"{TEST_TUNNEL_URL}/sessions/{session_id}/run_agent_query"
        )

        # Verify response
        assert response["success"] is True
        assert response["queryId"] == TEST_QUERY_ID

    @pytest.mark.asyncio
    async def test_run_agent_query_session_not_found(
        self, session_id, mock_sessions, mock_http_client
    ):
        """Test run_agent_query returns 404 when session doesn't exist"""
        # Mock session doesn't exist
        mock_sessions.contains.aio = AsyncMock(return_value=False)

        request = AgentQueryRequest(query="test", agent_mode="action", timeout_ms=60000)

        # Should raise HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await run_agent_query(session_id, request)

        assert exc_info.value.status_code == 404
        assert "not found" in str(exc_info.value.detail).lower()


class TestProxyLayerGetAgentQueryStatus:
    """Test GET /sessions/{session_id}/agent_queries/{query_id} endpoint (proxy layer)"""

    @pytest.mark.asyncio
    async def test_get_query_status_forwards_to_sandbox(
        self, session_id, query_id, mock_sessions, mock_http_client
    ):
        """Test that get_agent_query_status forwards request to sandbox"""
        # Mock sandbox response
        mock_http_client.get.return_value = Mock(
            status_code=200,
            json=lambda: {
                "success": True,
                "query": {
                    "queryId": query_id,
                    "sessionId": session_id,
                    "query": "Calculate sum",
                    "status": "completed",
                    "startedAt": time.time() - 10,
                    "completedAt": time.time(),
                    "durationMs": 10000,
                    "chunks": [],
                    "error": None,
                },
            },
        )
        mock_http_client.get.return_value.raise_for_status = Mock()

        # Call endpoint
        response = await get_agent_query_status(session_id, query_id)

        # Verify HTTP client was called with correct URL
        mock_http_client.get.assert_called_once()
        call_args = mock_http_client.get.call_args
        expected_url = (
            f"{TEST_TUNNEL_URL}/sessions/{session_id}/agent_queries/{query_id}"
        )
        assert call_args[0][0] == expected_url

        # Verify response
        assert response["success"] is True
        assert response["query"]["queryId"] == query_id
        assert response["query"]["status"] == "completed"

    @pytest.mark.asyncio
    async def test_get_query_status_session_not_found(
        self, session_id, query_id, mock_sessions, mock_http_client
    ):
        """Test get_agent_query_status returns 404 when session doesn't exist"""
        # Mock session doesn't exist
        mock_sessions.contains.aio = AsyncMock(return_value=False)

        # Should raise HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await get_agent_query_status(session_id, query_id)

        assert exc_info.value.status_code == 404
        assert session_id in str(exc_info.value.detail)

    @pytest.mark.asyncio
    async def test_get_query_status_tunnel_unavailable(
        self, session_id, query_id, mock_sessions, mock_http_client
    ):
        """Test get_agent_query_status returns 503 when tunnel unavailable"""
        # Mock session without tunnel_url
        mock_sessions.get.aio = AsyncMock(
            return_value={
                "session_id": session_id,
                "tunnel_url": None,
                "status": "creating",
            }
        )

        # Should raise HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await get_agent_query_status(session_id, query_id)

        assert exc_info.value.status_code == 503
        assert "tunnel" in str(exc_info.value.detail).lower()


class TestSandboxLayerGetAgentQueryStatus:
    """Test GET /sessions/{session_id}/agent_queries/{query_id} endpoint (sandbox layer)"""

    def test_get_query_status_returns_query_data(
        self, session_id, query_id, mock_agent_queries
    ):
        """Test that get_agent_query_status returns query data for valid query"""
        # Mock query data
        started_at = time.time() - 10
        completed_at = time.time()
        mock_agent_queries.__contains__ = Mock(return_value=True)
        mock_agent_queries.__getitem__ = Mock(
            return_value={
                "query_id": query_id,
                "session_id": session_id,
                "status": "completed",
                "user_query": "Calculate sum of A1:A10",
                "client_id": session_id,
                "agent_mode": "action",
                "created_at": started_at,
                "completed_at": completed_at,
                "result": {"message": "Query completed successfully"},
                "error": None,
                "chunks": [],
            }
        )

        # Call endpoint via TestClient
        client = TestClient(app)
        response = client.get(f"/sessions/{session_id}/agent_queries/{query_id}")

        # Verify response
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["query"]["queryId"] == query_id
        assert data["query"]["sessionId"] == session_id
        assert data["query"]["status"] == "completed"
        assert data["query"]["query"] == "Calculate sum of A1:A10"
        assert data["query"]["startedAt"] == started_at
        assert data["query"]["completedAt"] == completed_at
        # TODO: Test durationMs once field is added to model
        # assert data["query"]["durationMs"] == pytest.approx((completed_at - started_at) * 1000, rel=1)

    def test_get_query_status_query_not_found(
        self, session_id, query_id, mock_agent_queries
    ):
        """Test get_agent_query_status returns 404 when query doesn't exist"""
        # Mock query doesn't exist
        mock_agent_queries.__contains__ = Mock(return_value=False)

        # Call endpoint via TestClient
        client = TestClient(app)
        response = client.get(f"/sessions/{session_id}/agent_queries/{query_id}")

        # Verify 404 response
        assert response.status_code == 404
        assert b"Query not found" in response.content

    def test_get_query_status_wrong_session(
        self, session_id, query_id, mock_agent_queries
    ):
        """Test get_agent_query_status returns 404 when query belongs to different session"""
        # Mock query exists but belongs to different session
        different_session_id = "different-session-456"
        mock_agent_queries.__contains__ = Mock(return_value=True)
        mock_agent_queries.__getitem__ = Mock(
            return_value={
                "query_id": query_id,
                "session_id": different_session_id,  # Different session!
                "status": "completed",
                "user_query": "test",
                "created_at": time.time(),
                "completed_at": time.time(),
            }
        )

        # Call endpoint with wrong session_id via TestClient
        client = TestClient(app)
        response = client.get(f"/sessions/{session_id}/agent_queries/{query_id}")

        # Should return 404 (security - don't leak query existence)
        assert response.status_code == 404
        assert b"Query not found" in response.content

    def test_get_query_status_running_query(
        self, session_id, query_id, mock_agent_queries
    ):
        """Test get_agent_query_status returns correct data for running query"""
        # Mock running query
        started_at = time.time() - 5
        mock_agent_queries.__contains__ = Mock(return_value=True)
        mock_agent_queries.__getitem__ = Mock(
            return_value={
                "query_id": query_id,
                "session_id": session_id,
                "status": "running",
                "user_query": "Processing...",
                "client_id": session_id,
                "agent_mode": "action",
                "created_at": started_at,
                "completed_at": None,  # Still running
                "result": None,
                "error": None,
                "chunks": [],
            }
        )

        # Call endpoint via TestClient
        client = TestClient(app)
        response = client.get(f"/sessions/{session_id}/agent_queries/{query_id}")

        # Verify response
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["query"]["status"] == "running"
        assert data["query"]["completedAt"] is None
        # TODO: Test durationMs once field is added to model
        # Duration should be calculated from current time
        # assert data["query"]["durationMs"] > 5000  # At least 5 seconds


class TestEndpointURLStructure:
    """Test that endpoints use correct URL structure"""

    def test_proxy_endpoint_url_includes_session_id(self):
        """Verify proxy endpoint path includes session_id"""
        # Find the get_agent_query_status route
        route = None
        for r in session_router.routes:
            if "agent_queries" in r.path and r.methods == {"GET"}:
                route = r
                break

        assert route is not None, "GET agent_queries route not found"
        assert "{session_id}" in route.path
        assert "{query_id}" in route.path
        # Verify it's session-scoped, not global
        # Route includes the router prefix /sessions + the route path
        assert route.path in [
            "/{session_id}/agent_queries/{query_id}",
            "/sessions/{session_id}/agent_queries/{query_id}",
        ]

    def test_sandbox_endpoint_url_includes_session_id(self):
        """Verify sandbox endpoint path includes session_id"""
        # Find the get_agent_query_status route
        route = None
        for r in app.routes:
            if (
                hasattr(r, "path")
                and "agent_queries" in r.path
                and hasattr(r, "methods")
                and "GET" in r.methods
            ):
                route = r
                break

        assert route is not None, "GET agent_queries route not found"
        assert "{session_id}" in route.path
        assert "{query_id}" in route.path
        # Verify session-scoped path
        assert "/sessions/{session_id}/agent_queries/{query_id}" in route.path


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
