"""Tests for WorkbookClient (Phase 1 Direct HTTP Client)."""

from unittest.mock import Mock, patch

import pytest

from shortcut_sdk import WorkbookClient
from shortcut_sdk.client import WorkbookClientError


@pytest.fixture
def mock_session():
    """Create a mock requests session."""
    with patch("shortcut_sdk.client.requests.Session") as mock:
        yield mock


class TestWorkbookClient:
    """Test suite for WorkbookClient."""

    def test_initialization_creates_session(self, mock_session):
        """Test that client initialization creates a new session."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        # Mock successful session creation
        mock_response = Mock()
        mock_response.json.return_value = {"sessionId": "test-session-123"}
        mock_response.raise_for_status = Mock()
        mock_instance.post.return_value = mock_response

        client = WorkbookClient("http://localhost:3000")

        assert client.session_id == "test-session-123"
        assert client.base_url == "http://localhost:3000"
        mock_instance.post.assert_called_once()

    def test_initialization_with_existing_session(self, mock_session):
        """Test initialization with an existing session ID."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        client = WorkbookClient("http://localhost:3000", session_id="existing-session")

        assert client.session_id == "existing-session"
        # Should not call post to create a new session
        mock_instance.post.assert_not_called()

    def test_execute_success(self, mock_session):
        """Test successful code execution."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        # Mock session creation
        session_response = Mock()
        session_response.json.return_value = {"sessionId": "test-session"}
        session_response.raise_for_status = Mock()

        # Mock execution response
        exec_response = Mock()
        exec_response.json.return_value = {"success": True, "result": 42}
        exec_response.raise_for_status = Mock()

        mock_instance.post.side_effect = [session_response, exec_response]

        client = WorkbookClient("http://localhost:3000")
        result = client.execute("return 42;")

        assert result == 42

    def test_execute_failure(self, mock_session):
        """Test execution failure handling."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        # Mock session creation
        session_response = Mock()
        session_response.json.return_value = {"sessionId": "test-session"}
        session_response.raise_for_status = Mock()

        # Mock execution error
        exec_response = Mock()
        exec_response.json.return_value = {
            "success": False,
            "error": "ReferenceError: foo is not defined",
        }
        exec_response.raise_for_status = Mock()

        mock_instance.post.side_effect = [session_response, exec_response]

        client = WorkbookClient("http://localhost:3000")

        with pytest.raises(WorkbookClientError, match="ReferenceError"):
            client.execute("return foo;")

    def test_execute_without_session(self, mock_session):
        """Test that execute raises error when there's no session."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        client = WorkbookClient("http://localhost:3000", session_id="test")
        client.session_id = None  # Clear session

        with pytest.raises(WorkbookClientError, match="No active session"):
            client.execute("return 42;")

    def test_close(self, mock_session):
        """Test session cleanup."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        # Mock session creation
        session_response = Mock()
        session_response.json.return_value = {"sessionId": "test-session"}
        session_response.raise_for_status = Mock()
        mock_instance.post.return_value = session_response

        # Mock delete response
        delete_response = Mock()
        mock_instance.delete.return_value = delete_response

        client = WorkbookClient("http://localhost:3000")
        client.close()

        assert client.session_id is None
        mock_instance.delete.assert_called_once()
        mock_instance.close.assert_called_once()

    def test_context_manager(self, mock_session):
        """Test context manager protocol."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        # Mock session creation
        session_response = Mock()
        session_response.json.return_value = {"sessionId": "test-session"}
        session_response.raise_for_status = Mock()
        mock_instance.post.return_value = session_response

        with WorkbookClient("http://localhost:3000") as client:
            assert client.session_id == "test-session"

        # Verify cleanup was called
        mock_instance.delete.assert_called_once()
        mock_instance.close.assert_called_once()

    def test_base_url_trailing_slash(self, mock_session):
        """Test that trailing slashes are handled correctly."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        session_response = Mock()
        session_response.json.return_value = {"sessionId": "test-session"}
        session_response.raise_for_status = Mock()
        mock_instance.post.return_value = session_response

        client = WorkbookClient("http://localhost:3000/")

        assert client.base_url == "http://localhost:3000"

    def test_get_query_data_success(self, mock_session):
        """Test successful query data retrieval."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        # Mock session creation
        session_response = Mock()
        session_response.json.return_value = {"sessionId": "test-session"}
        session_response.raise_for_status = Mock()
        mock_instance.post.return_value = session_response

        # Mock query data response
        query_data_response = Mock()
        query_data_response.json.return_value = {
            "success": True,
            "query_id": "query-123",
            "session_id": "test-session",
            "share_link": "https://tryshortcut.ai/share/abc123",
            "share_id": "abc123",
            "conversation": {
                "id": "conv-1",
                "name": "Test Conversation",
                "messages": [{"role": "user", "content": "test"}],
                "createdAt": 1234567890.0,
                "lastUpdatedAt": 1234567890.0,
            },
            "console_errors": [],
        }
        query_data_response.raise_for_status = Mock()
        mock_instance.get.return_value = query_data_response

        client = WorkbookClient("http://localhost:3000")
        result = client.get_query_data("query-123")

        assert result["success"] is True
        assert result["share_link"] == "https://tryshortcut.ai/share/abc123"
        assert result["share_id"] == "abc123"
        assert result["conversation"]["id"] == "conv-1"
        mock_instance.get.assert_called_once_with(
            "http://localhost:3000/sessions/test-session/agent_queries/query-123/data",
            timeout=30,
        )

    def test_get_query_data_failure(self, mock_session):
        """Test query data retrieval failure."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        # Mock session creation
        session_response = Mock()
        session_response.json.return_value = {"sessionId": "test-session"}
        session_response.raise_for_status = Mock()
        mock_instance.post.return_value = session_response

        # Mock query data error
        query_data_response = Mock()
        query_data_response.json.return_value = {
            "success": False,
            "error": "Query not completed yet",
        }
        query_data_response.raise_for_status = Mock()
        mock_instance.get.return_value = query_data_response

        client = WorkbookClient("http://localhost:3000")

        with pytest.raises(WorkbookClientError, match="Query not completed yet"):
            client.get_query_data("query-123")

    def test_get_query_data_without_session(self, mock_session):
        """Test that get_query_data raises error when there's no session."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        client = WorkbookClient("http://localhost:3000", session_id="test")
        client.session_id = None

        with pytest.raises(WorkbookClientError, match="No active session"):
            client.get_query_data("query-123")
