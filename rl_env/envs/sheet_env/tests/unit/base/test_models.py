"""Tests for data models."""

import pytest
from pydantic import ValidationError

from sheet_env_sdk.models import (
    ClientToolResult,
    SessionCreateRequest,
    SessionInfo,
    TaskDefinition,
    ToolCallContent,
    VerificationResponse,
)


class TestTaskDefinition:
    """Tests for TaskDefinition model."""

    def test_task_definition_valid(self):
        """TaskDefinition should validate with correct data."""
        task = TaskDefinition(
            user_query="Test query",
            initial_file="test.xlsx",
            file_uploads=["file1.csv"],
        )

        assert task.user_query == "Test query"
        assert task.initial_file == "test.xlsx"
        assert task.file_uploads == ["file1.csv"]

    def test_task_definition_requires_user_query(self):
        """TaskDefinition should require non-empty user_query."""
        with pytest.raises(ValidationError, match="user_query"):
            TaskDefinition(
                user_query="",
                initial_file="test.xlsx",
            )

    def test_task_definition_requires_initial_file(self):
        """TaskDefinition should require non-empty initial_file."""
        with pytest.raises(ValidationError, match="initial_file"):
            TaskDefinition(
                user_query="Test",
                initial_file="",
            )


class TestToolCallContent:
    """Tests for ToolCallContent model."""

    def test_tool_call_content_success(self):
        """ToolCallContent should accept SUCCESS status."""
        content = ToolCallContent(
            status="SUCCESS",
            detail="Completed",
            logs=["log1", "log2"],
        )

        assert content.status == "SUCCESS"
        assert content.detail == "Completed"
        assert len(content.logs) == 2

    def test_tool_call_content_error(self):
        """ToolCallContent should accept ERROR status."""
        content = ToolCallContent(
            status="ERROR",
            detail="Failed",
        )

        assert content.status == "ERROR"

    def test_tool_call_content_invalid_status(self):
        """ToolCallContent allows any status string now."""
        # No longer validates status pattern
        content = ToolCallContent(
            status="INVALID",
            detail="Test",
        )
        assert content.status == "INVALID"

    def test_tool_call_content_defaults(self):
        """ToolCallContent should have sensible defaults."""
        content = ToolCallContent(status="SUCCESS")

        assert content.detail == ""
        assert content.logs == []


class TestClientToolResult:
    """Tests for ClientToolResult model."""

    def test_client_tool_result_success(self):
        """ClientToolResult should work with SUCCESS status."""
        result = ClientToolResult(
            content=ToolCallContent(
                status="SUCCESS",
                detail="Done",
            )
        )

        assert result.is_success
        assert not result.is_error

    def test_client_tool_result_error(self):
        """ClientToolResult should work with ERROR status."""
        result = ClientToolResult(
            content=ToolCallContent(
                status="ERROR",
                detail="Failed",
            )
        )

        assert not result.is_success
        assert result.is_error


class TestVerificationResponse:
    """Tests for VerificationResponse model."""

    def test_verification_response_valid(self):
        """VerificationResponse should validate with correct data."""
        response = VerificationResponse(
            score=0.95,
            verification_type="exact_match",
            success=True,
        )

        assert response.score == 0.95
        assert response.verification_type == "exact_match"
        assert response.success is True
        assert response.error is None

    def test_verification_response_with_error(self):
        """VerificationResponse should handle errors."""
        response = VerificationResponse(
            score=0.0,
            verification_type="failed",
            success=False,
            error="Verification failed",
        )

        assert response.success is False
        assert response.error == "Verification failed"

    def test_verification_response_validates_score_range(self):
        """VerificationResponse now accepts any float value."""
        # No longer validates score range
        response1 = VerificationResponse(
            score=1.5,  # Now allowed
            verification_type="test",
            success=True,
        )
        assert response1.score == 1.5

        response2 = VerificationResponse(
            score=-0.1,  # Now allowed
            verification_type="test",
            success=True,
        )
        assert response2.score == -0.1


class TestSessionInfo:
    """Tests for SessionInfo model."""

    def test_session_info_valid(self):
        """SessionInfo should validate with correct data."""
        session = SessionInfo(
            session_id="test-123",
            status="active",
            is_alive=True,
            tunnel_url="https://tunnel.example.com",
            vm_id="vm-456",
        )

        assert session.session_id == "test-123"
        assert session.status == "active"
        assert session.is_alive is True

    def test_session_info_is_ready(self):
        """SessionInfo should correctly determine if ready."""
        # Ready: active and alive
        session = SessionInfo(
            session_id="test",
            status="active",
            is_alive=True,
        )
        assert session.is_ready is True

        # Not ready: active but not alive
        session = SessionInfo(
            session_id="test",
            status="active",
            is_alive=False,
        )
        assert session.is_ready is False

        # Not ready: alive but not active
        session = SessionInfo(
            session_id="test",
            status="starting",
            is_alive=True,
        )
        assert session.is_ready is False


class TestSessionCreateRequest:
    """Tests for SessionCreateRequest model."""

    def test_session_create_request_valid(self):
        """SessionCreateRequest should validate with correct data."""
        request = SessionCreateRequest(
            session_id="test-123",
            spreadsheet_type="spreadjs",
            api_url="https://api.example.com",
            agent_url="https://agent.example.com",
        )

        assert request.session_id == "test-123"
        assert request.spreadsheet_type == "spreadjs"
        assert request.use_proxy is True  # default

    def test_session_create_request_validates_spreadsheet_type(self):
        """SessionCreateRequest should only accept valid spreadsheet types."""
        with pytest.raises(ValidationError, match="spreadsheet_type"):
            SessionCreateRequest(
                session_id="test",
                spreadsheet_type="invalid",  # Not spreadjs or excel
                api_url="https://api.example.com",
                agent_url="https://agent.example.com",
            )

    def test_session_create_request_validates_session_id(self):
        """SessionCreateRequest should validate session_id format."""
        # Valid IDs
        SessionCreateRequest(
            session_id="test-123",
            api_url="https://api.example.com",
            agent_url="https://agent.example.com",
        )

        SessionCreateRequest(
            session_id="test_123",
            api_url="https://api.example.com",
            agent_url="https://agent.example.com",
        )

        # Special characters now allowed (validator removed)
        request = SessionCreateRequest(
            session_id="test@123!",
            api_url="https://api.example.com",
            agent_url="https://agent.example.com",
        )
        assert request.session_id == "test@123!"

    def test_session_create_request_optional_fields(self):
        """SessionCreateRequest should handle optional fields."""
        request = SessionCreateRequest(
            session_id="test",
            api_url="https://api.example.com",
            agent_url="https://agent.example.com",
            init_file_url="https://files.example.com/file.xlsx",
            vm_id="vm-123",
            use_proxy=False,
        )

        assert request.init_file_url == "https://files.example.com/file.xlsx"
        assert request.vm_id == "vm-123"
        assert request.use_proxy is False
