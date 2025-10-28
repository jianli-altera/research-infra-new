"""Sheet Environment SDK - Python client for spreadsheet environment services."""

from importlib.metadata import version

from sheet_env_sdk import constants
from sheet_env_sdk.constants import ExecutionStatus, SessionStatus
from sheet_env_sdk.config import Config
from sheet_env_sdk.v0.core import SpreadsheetEnv
from sheet_env_sdk.v0 import from_task, get_task_info
from sheet_env_sdk.exceptions import (
    SheetEnvError,
    ConfigError,
    SessionError,
    ExecutionError,
    TimeoutError,
    VerificationError,
    NetworkError,
)
from sheet_env_sdk.models import (
    TaskDefinition,
    ToolCallContent,
    ClientToolResult,
    VerificationResponse,
    SessionInfo,
    SessionCreateRequest,
)

__version__ = version("sheet-env-sdk")

__all__ = [
    "constants",
    "ExecutionStatus",
    "SessionStatus",
    "Config",
    "SpreadsheetEnv",
    "from_task",
    "get_task_info",
    "SheetEnvError",
    "ConfigError",
    "SessionError",
    "ExecutionError",
    "TimeoutError",
    "VerificationError",
    "NetworkError",
    "TaskDefinition",
    "ToolCallContent",
    "ClientToolResult",
    "VerificationResponse",
    "SessionInfo",
    "SessionCreateRequest",
]
