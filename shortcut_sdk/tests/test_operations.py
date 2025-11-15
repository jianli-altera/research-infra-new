"""Tests for operations module (run_agent_query, run_agent_with_file)."""

from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from shortcut_sdk import WorkbookClient
from shortcut_sdk.client import WorkbookClientError
from shortcut_sdk.config import WorkbookClientConfig
from shortcut_sdk.operations import run_agent_query, run_agent_with_file


@pytest.fixture
def mock_client():
    """Create a mock WorkbookClient."""
    client = Mock(spec=WorkbookClient)
    client.session_id = "test-session-123"
    return client


class TestRunAgentQuery:
    """Test suite for run_agent_query operation."""

    def test_run_agent_query_basic(self, mock_client):
        """Test basic run_agent_query functionality."""
        # Mock run_query response
        mock_client.run_query.return_value = {
            "success": True,
            "queryId": "query-123",
        }

        # Mock wait_for_query_completion response
        mock_client.wait_for_query_completion.return_value = {
            "status": "completed",
            "durationMs": 5000,
            "result": "Success",
        }

        result = run_agent_query(mock_client, "Calculate sum")

        assert result["queryId"] == "query-123"
        assert result["status"] == "completed"
        assert result["durationMs"] == 5000

        # Verify run_query was called with correct timeout_sec (600s)
        mock_client.run_query.assert_called_once_with(
            "Calculate sum", agent_url=None, timeout_sec=600
        )

        # Verify wait was called with timeout + 30s buffer
        mock_client.wait_for_query_completion.assert_called_once_with(
            "query-123", max_wait_seconds=630, verbose=False
        )

    def test_run_agent_query_with_custom_timeout(self, mock_client):
        """Test run_agent_query with custom timeout."""
        mock_client.run_query.return_value = {
            "success": True,
            "queryId": "query-456",
        }

        mock_client.wait_for_query_completion.return_value = {
            "status": "completed",
            "durationMs": 10000,
        }

        result = run_agent_query(mock_client, "Long query", timeout=1200)

        # Verify timeout was passed correctly (in seconds)
        mock_client.run_query.assert_called_once_with(
            "Long query", agent_url=None, timeout_sec=1200
        )

        # Verify wait timeout includes buffer
        mock_client.wait_for_query_completion.assert_called_once_with(
            "query-456", max_wait_seconds=1230, verbose=False
        )

    def test_run_agent_query_with_agent_url(self, mock_client):
        """Test run_agent_query with custom agent URL."""
        mock_client.run_query.return_value = {
            "success": True,
            "queryId": "query-789",
        }

        mock_client.wait_for_query_completion.return_value = {
            "status": "completed",
            "durationMs": 3000,
        }

        result = run_agent_query(
            mock_client,
            "Test query",
            agent_url="https://custom-agent.example.com",
        )

        # Verify agent_url was passed through
        mock_client.run_query.assert_called_once_with(
            "Test query",
            agent_url="https://custom-agent.example.com",
            timeout_sec=600,
        )

    def test_run_agent_query_with_output_file(self, mock_client):
        """Test run_agent_query with file download."""
        mock_client.run_query.return_value = {
            "success": True,
            "queryId": "query-download",
        }

        mock_client.wait_for_query_completion.return_value = {
            "status": "completed",
            "durationMs": 4000,
        }

        result = run_agent_query(
            mock_client, "Format cells", output_file="/tmp/result.xlsx"
        )

        assert result["queryId"] == "query-download"

        # Verify download was called
        mock_client.download_file.assert_called_once_with("/tmp/result.xlsx")

    def test_run_agent_query_with_share_data(self, mock_client):
        """Test run_agent_query with share data retrieval."""
        mock_client.run_query.return_value = {
            "success": True,
            "queryId": "query-share",
        }

        mock_client.wait_for_query_completion.return_value = {
            "status": "completed",
            "durationMs": 6000,
        }

        mock_client.get_query_data.return_value = {
            "share_link": "https://tryshortcut.ai/share/abc123",
            "share_id": "abc123",
            "conversation": {"messages": []},
            "console_errors": [],
        }

        result = run_agent_query(
            mock_client, "Test query", include_share_data=True
        )

        assert result["share_link"] == "https://tryshortcut.ai/share/abc123"
        assert result["share_id"] == "abc123"
        assert "conversation" in result
        assert "console_errors" in result

        # Verify get_query_data was called
        mock_client.get_query_data.assert_called_once_with("query-share")

    def test_run_agent_query_verbose(self, mock_client, capsys):
        """Test run_agent_query with verbose output."""
        mock_client.run_query.return_value = {
            "success": True,
            "queryId": "query-verbose",
        }

        mock_client.wait_for_query_completion.return_value = {
            "status": "completed",
            "durationMs": 2000,
        }

        result = run_agent_query(mock_client, "Test", verbose=True)

        # Verify verbose flag was passed to wait_for_query_completion
        mock_client.wait_for_query_completion.assert_called_once_with(
            "query-verbose", max_wait_seconds=630, verbose=True
        )

        # Check for verbose output
        captured = capsys.readouterr()
        assert "Query started:" in captured.out or "query-verbose" in captured.out


class TestRunAgentWithFile:
    """Test suite for run_agent_with_file operation."""

    def test_run_agent_with_file_basic(self, tmp_path):
        """Test basic run_agent_with_file functionality."""
        # Create a temporary input file
        input_file = tmp_path / "input.xlsx"
        input_file.write_bytes(b"fake excel content")

        # Mock the client creation and operations
        mock_client = Mock(spec=WorkbookClient)
        mock_client.session_id = "test-session"
        mock_client.__enter__ = Mock(return_value=mock_client)
        mock_client.__exit__ = Mock(return_value=None)

        mock_client.run_query.return_value = {
            "success": True,
            "queryId": "query-file-123",
        }

        mock_client.wait_for_query_completion.return_value = {
            "status": "completed",
            "durationMs": 7000,
        }

        # Mock the config
        mock_config = Mock(spec=WorkbookClientConfig)
        mock_config.create_client.return_value = mock_client

        result = run_agent_with_file(
            client_config=mock_config,
            input_file=str(input_file),
            query="Format all cells",
        )

        assert result["sessionId"] == "test-session"
        assert result["queryId"] == "query-file-123"
        assert result["durationMs"] == 7000

        # Verify file was uploaded
        mock_client.upload_file.assert_called_once_with(str(input_file))

        # Verify query was run
        mock_client.run_query.assert_called_once()

    def test_run_agent_with_file_custom_timeout(self, tmp_path):
        """Test run_agent_with_file with custom timeout."""
        input_file = tmp_path / "input.xlsx"
        input_file.write_bytes(b"fake excel content")

        mock_client = Mock(spec=WorkbookClient)
        mock_client.session_id = "test-session"
        mock_client.__enter__ = Mock(return_value=mock_client)
        mock_client.__exit__ = Mock(return_value=None)

        mock_client.run_query.return_value = {
            "success": True,
            "queryId": "query-timeout",
        }

        mock_client.wait_for_query_completion.return_value = {
            "status": "completed",
            "durationMs": 15000,
        }

        mock_config = Mock(spec=WorkbookClientConfig)
        mock_config.create_client.return_value = mock_client

        result = run_agent_with_file(
            client_config=mock_config,
            input_file=str(input_file),
            query="Complex operation",
            timeout=1800,  # 30 minutes
        )

        # Verify timeout was passed correctly (in seconds)
        mock_client.run_query.assert_called_once_with(
            "Complex operation", agent_url=None, timeout_sec=1800
        )

    def test_run_agent_with_file_and_output(self, tmp_path):
        """Test run_agent_with_file with output file."""
        input_file = tmp_path / "input.xlsx"
        input_file.write_bytes(b"fake excel content")
        output_file = tmp_path / "output.xlsx"

        mock_client = Mock(spec=WorkbookClient)
        mock_client.session_id = "test-session"
        mock_client.__enter__ = Mock(return_value=mock_client)
        mock_client.__exit__ = Mock(return_value=None)

        mock_client.run_query.return_value = {
            "success": True,
            "queryId": "query-output",
        }

        mock_client.wait_for_query_completion.return_value = {
            "status": "completed",
            "durationMs": 5000,
        }

        mock_config = Mock(spec=WorkbookClientConfig)
        mock_config.create_client.return_value = mock_client

        result = run_agent_with_file(
            client_config=mock_config,
            input_file=str(input_file),
            query="Process data",
            output_file=str(output_file),
        )

        # Verify download was called
        mock_client.download_file.assert_called_once_with(str(output_file))

    def test_run_agent_with_file_verbose(self, tmp_path, capsys):
        """Test run_agent_with_file with verbose output."""
        input_file = tmp_path / "input.xlsx"
        input_file.write_bytes(b"fake excel content")

        mock_client = Mock(spec=WorkbookClient)
        mock_client.session_id = "test-session-verbose"
        mock_client.__enter__ = Mock(return_value=mock_client)
        mock_client.__exit__ = Mock(return_value=None)

        mock_client.run_query.return_value = {
            "success": True,
            "queryId": "query-verbose",
        }

        mock_client.wait_for_query_completion.return_value = {
            "status": "completed",
            "durationMs": 3000,
        }

        mock_config = Mock(spec=WorkbookClientConfig)
        mock_config.create_client.return_value = mock_client

        result = run_agent_with_file(
            client_config=mock_config,
            input_file=str(input_file),
            query="Test",
            verbose=True,
        )

        # Check for verbose output
        captured = capsys.readouterr()
        assert (
            "Session created:" in captured.out
            or "test-session-verbose" in captured.out
        )
