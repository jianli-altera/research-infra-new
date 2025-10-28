"""Tests for AgentClient."""

from unittest.mock import AsyncMock

import pytest
import respx
from httpx import Response

from sheet_env_sdk.clients import AgentClient
from sheet_env_sdk.exceptions import ExecutionError, NetworkError, TimeoutError
from sheet_env_sdk.models import ClientToolResult


@pytest.fixture
def agent_client():
    """Create an AgentClient for testing."""
    return AgentClient(
        base_url="https://test-agent.example.com",
        bearer_token="test-token",
    )


class TestAgentClient:
    """Tests for AgentClient."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_post_custom_event_success(self, agent_client):
        """Should post custom event."""
        respx.post("https://test-agent.example.com/session-123/events").mock(
            return_value=Response(200, json={"status": "ok"})
        )

        result = await agent_client.post_custom_event(
            client_id="session-123",
            event_name="test-event",
            event_data={"key": "value"},
        )

        assert result["status"] == "ok"

    @pytest.mark.asyncio
    @respx.mock
    async def test_execute_code_success(self, agent_client):
        """Should execute code and return results."""
        # Mock post event
        respx.post("https://test-agent.example.com/session-123/events").mock(
            return_value=Response(200, json={"status": "ok"})
        )

        # Mock get result
        respx.get("https://test-agent.example.com/call-456/exec").mock(
            return_value=Response(
                200,
                json={
                    "content": {
                        "status": "SUCCESS",
                        "detail": "Executed successfully",
                        "logs": ["log1", "log2"],
                    },
                    "artifact": {"checkpoint_id": "call-456"},
                },
            )
        )

        result = await agent_client.execute_code(
            code="async function execute() { return 'test'; }",
            tool_call_id="call-456",
            session_id="session-123",
        )

        assert isinstance(result, ClientToolResult)
        assert result.is_success
        assert result.content.detail == "Executed successfully"
        assert len(result.content.logs) == 2

    @pytest.mark.asyncio
    @respx.mock
    async def test_execute_code_error(self, agent_client):
        """Should handle code execution errors."""
        respx.post("https://test-agent.example.com/session-123/events").mock(
            return_value=Response(200, json={"status": "ok"})
        )

        respx.get("https://test-agent.example.com/call-456/exec").mock(
            return_value=Response(
                200,
                json={
                    "content": {
                        "status": "ERROR",
                        "detail": "Execution failed",
                        "logs": ["Error occurred"],
                    },
                    "artifact": None,
                },
            )
        )

        result = await agent_client.execute_code(
            code="invalid code",
            tool_call_id="call-456",
            session_id="session-123",
        )

        assert result.is_error
        assert "failed" in result.content.detail.lower()

    @pytest.mark.asyncio
    @respx.mock
    async def test_execute_code_timeout(self, agent_client):
        """Should handle timeout gracefully."""
        respx.post("https://test-agent.example.com/session-123/events").mock(
            return_value=Response(200, json={"status": "ok"})
        )

        # Mock continuous 408 responses
        respx.get("https://test-agent.example.com/call-456/exec").mock(return_value=Response(408))

        result = await agent_client.execute_code(
            code="slow code",
            tool_call_id="call-456",
            session_id="session-123",
            timeout=2,  # Short timeout for testing
        )

        assert result.is_error
        assert "timeout" in result.content.detail.lower()

    @pytest.mark.asyncio
    @respx.mock
    async def test_restore_checkpoint_success(self, agent_client):
        """Should restore checkpoint."""
        respx.post("https://test-agent.example.com/session-123/events").mock(
            return_value=Response(200, json={"status": "ok"})
        )

        respx.get("https://test-agent.example.com/call-restore-789/exec").mock(
            return_value=Response(
                200,
                json={
                    "content": {
                        "status": "SUCCESS",
                        "detail": "Checkpoint restored",
                        "logs": [],
                    },
                    "artifact": None,
                },
            )
        )

        result = await agent_client.restore_checkpoint(
            tool_call_id="call-restore-789",
            checkpoint_id="call-456",
            session_id="session-123",
        )

        assert result.is_success
        assert "restored" in result.content.detail.lower()

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_checkpoint_success(self, agent_client):
        """Should download checkpoint file."""
        checkpoint_data = b"checkpoint file content"
        respx.get("https://test-agent.example.com/call-456/checkpoint").mock(
            return_value=Response(200, content=checkpoint_data)
        )

        result = await agent_client.get_checkpoint("call-456")

        assert result == checkpoint_data

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_checkpoint_not_found(self, agent_client):
        """Should return None for missing checkpoint."""
        respx.get("https://test-agent.example.com/missing/checkpoint").mock(
            return_value=Response(404)
        )

        result = await agent_client.get_checkpoint("missing")

        assert result is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_tool_result_polling_retry(self, agent_client):
        """Should retry on 408 timeout and eventually succeed."""
        respx.post("https://test-agent.example.com/session-123/events").mock(
            return_value=Response(200, json={"status": "ok"})
        )

        # First two calls return 408, third succeeds
        route = respx.get("https://test-agent.example.com/call-456/exec").mock(
            side_effect=[
                Response(408),
                Response(408),
                Response(
                    200,
                    json={
                        "content": {
                            "status": "SUCCESS",
                            "detail": "Done",
                            "logs": [],
                        },
                        "artifact": None,
                    },
                ),
            ]
        )

        result = await agent_client.execute_code(
            code="test",
            tool_call_id="call-456",
            session_id="session-123",
            timeout=10,
        )

        assert result.is_success
        assert route.call_count == 3  # Retried twice, then succeeded

    @pytest.mark.asyncio
    async def test_execute_code_timeout_error_handling(self, agent_client):
        """Should handle TimeoutError distinctly from ExecutionError."""
        agent_client.post_custom_event = AsyncMock(return_value={"status": "ok"})
        agent_client._get_tool_result = AsyncMock(
            side_effect=TimeoutError(
                "Timeout waiting for tool result after 10.0s. "
                "Consider making code execution smaller/faster or increasing timeout."
            )
        )

        result = await agent_client.execute_code(
            code="test_code",
            tool_call_id="test_id",
            session_id="test_session",
            timeout=10,
        )

        assert result.is_error
        assert "Timeout waiting for tool result after 10.0s" in result.content.detail
        assert "Consider making code execution" in result.content.detail

    @pytest.mark.asyncio
    async def test_execute_code_network_error_handling(self, agent_client):
        """Should handle NetworkError properly and not report as timeout."""
        agent_client.post_custom_event = AsyncMock(
            side_effect=NetworkError("Connection refused to server")
        )

        result = await agent_client.execute_code(
            code="test_code",
            tool_call_id="test_id",
            session_id="test_session",
            timeout=60,
        )

        assert result.is_error
        assert "Network error during code execution" in result.content.detail
        assert "Connection refused" in result.content.detail
        assert "timeout" not in result.content.detail.lower()

    @pytest.mark.asyncio
    async def test_execute_code_execution_error_handling(self, agent_client):
        """Should handle non-timeout ExecutionError properly."""
        agent_client.post_custom_event = AsyncMock(return_value={"status": "ok"})
        agent_client._get_tool_result = AsyncMock(
            side_effect=ExecutionError("Failed to parse response: invalid JSON")
        )

        result = await agent_client.execute_code(
            code="test_code",
            tool_call_id="test_id",
            session_id="test_session",
            timeout=60,
        )

        assert result.is_error
        assert "Code execution failed" in result.content.detail
        assert "invalid JSON" in result.content.detail
        assert "timeout" not in result.content.detail.lower()

    @pytest.mark.asyncio
    async def test_execute_code_unexpected_error_handling(self, agent_client):
        """Should handle unexpected errors gracefully."""
        agent_client.post_custom_event = AsyncMock(
            side_effect=ValueError("Unexpected value error")
        )

        result = await agent_client.execute_code(
            code="test_code",
            tool_call_id="test_id",
            session_id="test_session",
            timeout=60,
        )

        assert result.is_error
        assert "Unexpected error during code execution" in result.content.detail
        assert "Unexpected value error" in result.content.detail
        assert "timeout" not in result.content.detail.lower()

    @pytest.mark.asyncio
    async def test_restore_checkpoint_timeout_error_handling(self, agent_client):
        """Should handle TimeoutError in restore_checkpoint."""
        agent_client.post_custom_event = AsyncMock(return_value={"status": "ok"})
        agent_client._get_tool_result = AsyncMock(
            side_effect=TimeoutError("Timeout waiting for tool result after 5.0s.")
        )

        result = await agent_client.restore_checkpoint(
            tool_call_id="restore_id",
            checkpoint_id="checkpoint_id",
            session_id="test_session",
            timeout=5,
        )

        assert result.is_error
        assert "Timeout waiting for tool result after 5.0s" in result.content.detail

    @pytest.mark.asyncio
    async def test_restore_checkpoint_network_error_handling(self, agent_client):
        """Should handle NetworkError in restore_checkpoint."""
        agent_client.post_custom_event = AsyncMock(side_effect=NetworkError("Network timeout"))

        result = await agent_client.restore_checkpoint(
            tool_call_id="restore_id",
            checkpoint_id="checkpoint_id",
            session_id="test_session",
            timeout=60,
        )

        assert result.is_error
        assert "Network error during checkpoint restore" in result.content.detail
        assert "Network timeout" in result.content.detail

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_result(self, agent_client):
        """Should get result of a previous execution."""
        respx.get("https://test-agent.example.com/call-456/exec").mock(
            return_value=Response(
                200,
                json={
                    "content": {
                        "status": "SUCCESS",
                        "detail": "Executed successfully",
                        "logs": ["log1"],
                    },
                    "artifact": {"checkpoint_id": "call-456"},
                },
            )
        )

        result = await agent_client.get_result(tool_call_id="call-456")

        assert isinstance(result, ClientToolResult)
        assert result.is_success
        assert result.content.detail == "Executed successfully"

    @pytest.mark.asyncio
    @respx.mock
    async def test_submit_code(self, agent_client):
        """Should submit code and return tool_call_id."""
        respx.post("https://test-agent.example.com/session-123/events").mock(
            return_value=Response(200, json={"status": "ok"})
        )

        tool_call_id = await agent_client.submit_code(
            code="async function execute() { return 'test'; }",
            tool_call_id="call-submit-1",
            session_id="session-123",
        )

        assert tool_call_id == "call-submit-1"

    @pytest.mark.asyncio
    @respx.mock
    async def test_submit_code_and_get_result_workflow(self, agent_client):
        """Should support submit_code followed by get_result."""
        # Mock post event
        respx.post("https://test-agent.example.com/session-123/events").mock(
            return_value=Response(200, json={"status": "ok"})
        )

        # Submit code
        tool_call_id = await agent_client.submit_code(
            code="async function execute() { return 'test'; }",
            tool_call_id="call-workflow-1",
            session_id="session-123",
        )
        assert tool_call_id == "call-workflow-1"

        # Mock get result
        respx.get("https://test-agent.example.com/call-workflow-1/exec").mock(
            return_value=Response(
                200,
                json={
                    "content": {
                        "status": "SUCCESS",
                        "detail": "Completed",
                        "logs": [],
                    },
                    "artifact": None,
                },
            )
        )

        # Get result
        result = await agent_client.get_result(tool_call_id=tool_call_id, timeout=10)
        assert result.is_success
        assert result.content.detail == "Completed"

    @pytest.mark.asyncio
    @respx.mock
    async def test_submit_code_network_error(self, agent_client):
        """Should raise NetworkError if submit fails."""
        respx.post("https://test-agent.example.com/session-123/events").mock(
            return_value=Response(500, json={"error": "Server error"})
        )

        with pytest.raises(NetworkError):
            await agent_client.submit_code(
                code="test",
                tool_call_id="call-error-1",
                session_id="session-123",
            )
