"""
Shared request/response models for SpreadJS webenv server.

These models are used by both session_api.py (session management API)
and spreadjs_env_app.py (sandbox environment app).
"""

from typing import Literal, Optional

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

    status: str
    file_url: str
    file_path: str
    filename: str
    size: int
