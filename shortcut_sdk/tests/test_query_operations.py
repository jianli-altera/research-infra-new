"""Tests for query operations (run_query, wait_for_query_completion, etc.)."""

import time
from unittest.mock import Mock, patch

import pytest

from shortcut_sdk import WorkbookClient
from shortcut_sdk.client import QueryTimeoutError, WorkbookClientError


@pytest.fixture
def mock_session():
    """Create a mock requests session."""
    with patch("shortcut_sdk.client.requests.Session") as mock:
        yield mock


@pytest.fixture
def client_with_session(mock_session):
    """Create a WorkbookClient with a mocked session."""
    mock_instance = Mock()
    mock_session.return_value = mock_instance

    # Mock session creation
    session_response = Mock()
    session_response.json.return_value = {"sessionId": "test-session-123"}
    session_response.raise_for_status = Mock()
    mock_instance.post.return_value = session_response

    client = WorkbookClient("http://localhost:3000")
    return client, mock_instance


class TestRunQuery:
    """Test suite for run_query method."""

    def test_run_query_success_with_defaults(self, client_with_session):
        """Test run_query with default timeout parameters."""
        client, mock_instance = client_with_session

        # Mock query response
        query_response = Mock()
        query_response.json.return_value = {
            "success": True,
            "queryId": "query-123",
        }
        query_response.raise_for_status = Mock()
        mock_instance.post.return_value = query_response

        result = client.run_query("Calculate sum")

        assert result["queryId"] == "query-123"
        assert result["success"] is True

        # Verify the call was made with correct timeout_ms (default 600s * 1000 = 600000ms)
        call_args = mock_instance.post.call_args
        assert call_args[1]["json"]["query"] == "Calculate sum"
        assert call_args[1]["json"]["timeout_ms"] == 600000
        assert call_args[1]["timeout"] == 30  # HTTP timeout

    def test_run_query_with_custom_timeout_sec(self, client_with_session):
        """Test run_query with custom timeout_sec."""
        client, mock_instance = client_with_session

        # Mock query response
        query_response = Mock()
        query_response.json.return_value = {
            "success": True,
            "queryId": "query-456",
        }
        query_response.raise_for_status = Mock()
        mock_instance.post.return_value = query_response

        result = client.run_query("Complex query", timeout_sec=1200)

        assert result["queryId"] == "query-456"

        # Verify timeout_sec was converted to milliseconds correctly (1200s * 1000 = 1200000ms)
        call_args = mock_instance.post.call_args
        assert call_args[1]["json"]["timeout_ms"] == 1200000

    def test_run_query_with_custom_http_timeout(self, client_with_session):
        """Test run_query with custom HTTP timeout."""
        client, mock_instance = client_with_session

        # Mock query response
        query_response = Mock()
        query_response.json.return_value = {
            "success": True,
            "queryId": "query-789",
        }
        query_response.raise_for_status = Mock()
        mock_instance.post.return_value = query_response

        result = client.run_query("Quick query", http_timeout=10)

        assert result["queryId"] == "query-789"

        # Verify HTTP timeout was passed correctly
        call_args = mock_instance.post.call_args
        assert call_args[1]["timeout"] == 10

    def test_run_query_with_agent_url(self, client_with_session):
        """Test run_query with custom agent URL."""
        client, mock_instance = client_with_session

        # Mock query response
        query_response = Mock()
        query_response.json.return_value = {
            "success": True,
            "queryId": "query-abc",
        }
        query_response.raise_for_status = Mock()
        mock_instance.post.return_value = query_response

        result = client.run_query(
            "Test query",
            agent_url="https://custom-agent.example.com",
            timeout_sec=300,
        )

        assert result["queryId"] == "query-abc"

        # Verify agent_url was included
        call_args = mock_instance.post.call_args
        assert call_args[1]["json"]["agent_url"] == "https://custom-agent.example.com"

    def test_run_query_failure_no_query_id(self, client_with_session):
        """Test run_query when response doesn't contain queryId."""
        client, mock_instance = client_with_session

        # Mock invalid query response
        query_response = Mock()
        query_response.json.return_value = {"success": False}
        query_response.raise_for_status = Mock()
        mock_instance.post.return_value = query_response

        with pytest.raises(WorkbookClientError, match="Failed to start query"):
            client.run_query("Bad query")

    def test_run_query_without_session(self, mock_session):
        """Test that run_query raises error when there's no session."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        client = WorkbookClient("http://localhost:3000", session_id="test")
        client.session_id = None

        with pytest.raises(WorkbookClientError, match="No active session"):
            client.run_query("Test query")


class TestWaitForQueryCompletion:
    """Test suite for wait_for_query_completion method."""

    def test_wait_for_completion_immediate_success(self, client_with_session):
        """Test wait_for_query_completion when query completes immediately."""
        client, mock_instance = client_with_session

        # Mock query status response (completed)
        status_response = Mock()
        status_response.json.return_value = {
            "query": {"status": "completed", "result": "Success"}
        }
        status_response.raise_for_status = Mock()
        mock_instance.get.return_value = status_response

        result = client.wait_for_query_completion("query-123")

        assert result["status"] == "completed"
        assert result["result"] == "Success"
        assert "durationMs" in result

    def test_wait_for_completion_after_polling(self, client_with_session):
        """Test wait_for_query_completion with polling."""
        client, mock_instance = client_with_session

        # Mock multiple status checks (running -> completed)
        status_responses = [
            {"query": {"status": "pending"}},
            {"query": {"status": "running"}},
            {"query": {"status": "completed", "result": "Done"}},
        ]

        mock_get = Mock()
        mock_get.json.side_effect = status_responses
        mock_get.raise_for_status = Mock()
        mock_instance.get.return_value = mock_get

        with patch("time.sleep"):  # Speed up the test
            result = client.wait_for_query_completion(
                "query-456", max_wait_seconds=60, poll_interval=1.0
            )

        assert result["status"] == "completed"
        assert mock_instance.get.call_count == 3

    def test_wait_for_completion_query_error(self, client_with_session):
        """Test wait_for_query_completion when query fails."""
        client, mock_instance = client_with_session

        # Mock error status
        status_response = Mock()
        status_response.json.return_value = {
            "query": {"status": "error", "error": "Execution failed"}
        }
        status_response.raise_for_status = Mock()
        mock_instance.get.return_value = status_response

        with pytest.raises(WorkbookClientError, match="Execution failed"):
            client.wait_for_query_completion("query-789")

    def test_wait_for_completion_timeout(self, client_with_session):
        """Test wait_for_query_completion timeout."""
        client, mock_instance = client_with_session

        # Mock status that never completes
        status_response = Mock()
        status_response.json.return_value = {"query": {"status": "running"}}
        status_response.raise_for_status = Mock()
        mock_instance.get.return_value = status_response

        with patch("time.sleep"):  # Speed up the test
            with patch("time.time") as mock_time:
                # Simulate time passing
                mock_time.side_effect = [0, 5, 10, 15, 20, 25, 30, 35]

                with pytest.raises(QueryTimeoutError, match="timed out after 30s"):
                    client.wait_for_query_completion(
                        "query-never-ends", max_wait_seconds=30, poll_interval=5.0
                    )

    def test_wait_for_completion_no_timeout(self, client_with_session):
        """Test wait_for_query_completion with no timeout (None)."""
        client, mock_instance = client_with_session

        # Mock status that eventually completes
        status_responses = [
            {"query": {"status": "running"}},
            {"query": {"status": "running"}},
            {"query": {"status": "completed", "result": "Done"}},
        ]

        mock_get = Mock()
        mock_get.json.side_effect = status_responses
        mock_get.raise_for_status = Mock()
        mock_instance.get.return_value = mock_get

        with patch("time.sleep"):  # Speed up the test
            result = client.wait_for_query_completion(
                "query-no-timeout", max_wait_seconds=None, poll_interval=0.1
            )

        assert result["status"] == "completed"

    def test_wait_for_completion_verbose(self, client_with_session, capsys):
        """Test wait_for_query_completion with verbose output."""
        client, mock_instance = client_with_session

        # Mock status responses
        status_responses = [
            {"query": {"status": "running"}},
            {"query": {"status": "completed", "result": "Success"}},
        ]

        mock_get = Mock()
        mock_get.json.side_effect = status_responses
        mock_get.raise_for_status = Mock()
        mock_instance.get.return_value = mock_get

        with patch("time.sleep"):
            result = client.wait_for_query_completion(
                "query-verbose", max_wait_seconds=60, verbose=True
            )

        assert result["status"] == "completed"

        # Check verbose output
        captured = capsys.readouterr()
        assert "Status:" in captured.out
        assert "running" in captured.out or "completed" in captured.out


class TestGetQueryStatus:
    """Test suite for get_query_status method."""

    def test_get_query_status_success(self, client_with_session):
        """Test get_query_status with successful response."""
        client, mock_instance = client_with_session

        # Mock status response
        status_response = Mock()
        status_response.json.return_value = {
            "query": {"status": "running", "progress": 50}
        }
        status_response.raise_for_status = Mock()
        mock_instance.get.return_value = status_response

        result = client.get_query_status("query-123")

        assert result["status"] == "running"
        assert result["progress"] == 50

    def test_get_query_status_without_session(self, mock_session):
        """Test that get_query_status raises error when there's no session."""
        mock_instance = Mock()
        mock_session.return_value = mock_instance

        client = WorkbookClient("http://localhost:3000", session_id="test")
        client.session_id = None

        with pytest.raises(WorkbookClientError, match="No active session"):
            client.get_query_status("query-123")
