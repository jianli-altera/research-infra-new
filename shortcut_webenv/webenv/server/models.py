"""
Shared request/response models for SpreadJS webenv server.

These models are used by both session_api.py (session management API)
and spreadjs_env_app.py (sandbox environment app).
"""

from typing import Any, Literal, Optional

from pydantic import BaseModel

# Define sheet environment types
SheetEnvType = Literal["spreadjs", "headless-spreadjs", "excel"]


class UserInputRequest(BaseModel):
    """Request model for submitting user input to a SpreadJS session."""

    user_query: str
    file_uploads: Optional[list[str]] = None
    timeout_ms: int = 600000


class ExecuteCodeRequest(BaseModel):
    """Request model for executing code in a SpreadJS session."""

    code: str


class WriteMetadataRequest(BaseModel):
    """Request model for writing session metadata."""

    session_id: str
    session_data: dict


class FileUploadResponse(BaseModel):
    """Response model for file upload operations."""

    success: bool  # Consistent with other API responses
    status: str  # Legacy field - DEPRECATED, use 'success' instead
    file_url: str
    file_path: str
    filename: str
    size: int


class FileUploadBase64Request(BaseModel):
    """Request model for JSON-based file upload with base64 content."""

    filename: str
    base64: str  # Base64-encoded file content


class AgentQueryRequest(BaseModel):
    """Request model for running an agent query asynchronously."""

    query: str
    client_id: Optional[str] = None  # Optional since session_id comes from URL path
    agent_mode: str = "action"
    agent_url: Optional[str] = None
    file_uploads: Optional[list[str]] = None
    timeout_ms: int = 600000


class AgentQueryResponse(BaseModel):
    """Response model for agent query submission (returns immediately)."""

    success: bool
    queryId: str  # SDK uses camelCase
    message: str


class AgentQueryConflictResponse(BaseModel):
    """Response model when session already has a running query."""

    success: bool
    error: str
    runningQueryId: Optional[str] = None
    runningQuery: Optional[str] = None


class QueryDetail(BaseModel):
    """Detailed query information for status endpoint."""

    queryId: str
    sessionId: str
    query: str
    clientId: Optional[str] = None
    status: str
    startedAt: float
    completedAt: Optional[float] = None
    # TODO: Add durationMs field once client is ready to consume it
    # durationMs: float
    chunks: list = []  # SSE chunks from agent
    error: Optional[str] = None


class AgentQueryStatusResponse(BaseModel):
    """Response model for polling agent query status."""

    success: bool
    query: QueryDetail


class ConversationDetail(BaseModel):
    """Conversation data structure from automation API."""

    id: str
    name: str
    messages: list[Any]  # Message objects from conversation store
    createdAt: float
    lastUpdatedAt: float


class QueryDataResponse(BaseModel):
    """Response model for query data endpoint (share link + conversation)."""

    success: bool
    query_id: str
    session_id: str
    share_link: Optional[str] = None
    share_id: Optional[str] = None
    conversation: Optional[ConversationDetail] = None
    console_errors: Optional[list[str]] = None  # Kept for backward compatibility
    error: Optional[str] = None
