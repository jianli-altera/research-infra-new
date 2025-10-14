import logging
from typing import Any, Dict, List, Literal, Optional, TypedDict

from langchain_core.messages import (
    BaseMessage,
)
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# This is copied from longcut/agent/state.py
class FileUploadData(TypedDict):
    type: Literal["image", "file", "text"]
    file_id: str
    mime_type: str
    name: str


# This is essentially AgentState from longcut/agent/state.py
# But user input really just need the following fields
class AgentState(TypedDict):
    messages: list[BaseMessage]
    file_uploads: list[FileUploadData]
    ai_rules: str | None


class StreamRunRequest(BaseModel):
    """Request for streaming a run"""

    input: AgentState
    config: RunnableConfig
    stream_mode: List[str] = Field(default=["messages", "values", "messages-tuple"])
    assistant_id: str = "agent"
    on_disconnect: str = "cancel"


class ClientToolResult(BaseModel):
    """Result from a tool execution"""

    content: Dict[str, Any]
    artifact: Optional[Dict[str, Any]] = None


class CustomEvent(BaseModel):
    """A custom event"""

    name: str
    data: Dict[str, Any]


class UserInfo(BaseModel):
    identity: str
    is_authenticated: bool
    email: Optional[str] = None
    name: Optional[str] = None
