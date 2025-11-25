"""Data models using Pydantic for validation."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

from sheet_env_sdk import constants


class TaskDefinition(BaseModel):
    """Task definition from benchmark service."""

    user_query: str = Field(..., min_length=1, description="Task description")
    initial_file: str = Field(..., min_length=1, description="Initial file path")
    file_uploads: List[str] = Field(default_factory=list, description="Additional files")


class ToolCallContent(BaseModel):
    """Content returned from tool execution."""

    status: str = Field(..., description="Execution status")
    detail: str = Field(default="", description="Execution detail message")
    logs: List[str] = Field(default_factory=list, description="Console logs")


class ClientToolResult(BaseModel):
    """Result container for tool execution."""

    content: ToolCallContent = Field(..., description="Execution content")
    artifact: Optional[Any] = Field(default=None, description="Optional artifact data")

    @property
    def is_success(self) -> bool:
        """Check if execution was successful."""
        return self.content.status == constants.ExecutionStatus.SUCCESS.value

    @property
    def is_error(self) -> bool:
        """Check if execution failed."""
        return self.content.status == constants.ExecutionStatus.ERROR.value


class VerificationResponse(BaseModel):
    """Response from verification service."""

    score: float = Field(..., description="Verification score")
    verification_type: str = Field(..., description="Type of verification")
    success: bool = Field(..., description="Whether verification passed")
    error: Optional[str] = Field(default=None, description="Error message if failed")


class SessionInfo(BaseModel):
    """Session information from session service."""

    session_id: str = Field(..., description="Session identifier")
    status: str = Field(..., description="Session status")
    is_alive: bool = Field(default=False, description="Whether session is alive")
    tunnel_url: Optional[str] = Field(default=None, description="Direct tunnel URL")
    agent_url: Optional[str] = Field(default=None, description="Agent URL for session")
    vm_id: Optional[str] = Field(default=None, description="VM ID")
    last_lease: Optional[str] = Field(default=None, description="Last lease timestamp")

    @property
    def is_ready(self) -> bool:
        """Check if session is ready for use."""
        return self.status == constants.SessionStatus.ACTIVE.value and self.is_alive


class SessionCreateRequest(BaseModel):
    """Request to create a new session."""

    session_id: str = Field(..., min_length=1, description="Session identifier")
    spreadsheet_type: Literal["spreadjs", "excel"] = Field(
        default=constants.DEFAULT_SPREADSHEET_TYPE,
        description="Spreadsheet type",
    )
    init_file_url: Optional[str] = Field(default=None, description="Initial file URL")
    vm_id: Optional[str] = Field(default=None, description="VM ID to pin to")
    api_url: str = Field(..., description="Spreadsheet API URL")
    agent_url: str = Field(..., description="Agent service URL")
    use_proxy: bool = Field(default=constants.DEFAULT_USE_PROXY, description="Use proxy for agent")
    # Infrastructure parameters (optional, for advanced use)
    timeout: int = Field(
        default=constants.DEFAULT_SANDBOX_TIMEOUT, description="Sandbox lifetime in seconds"
    )
    cpu: int = Field(default=constants.DEFAULT_SANDBOX_CPU, description="CPU cores for sandbox")
    memory: int = Field(
        default=constants.DEFAULT_SANDBOX_MEMORY, description="Memory in MB for sandbox"
    )
