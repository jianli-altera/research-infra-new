"""Constants for Sheet Environment SDK.

This module contains important constants used throughout the SDK, making it easier
for users to understand default values, timeouts, and configuration options.
"""

from enum import Enum
from getpass import getuser

# =============================================================================
# Default Service URLs
# =============================================================================

DEFAULT_SESSION_URL = "https://fairies-dev--spreadsheet-session-api-session-api.modal.run"
"""Default session service base URL for managing spreadsheet sessions."""

DEFAULT_AGENT_URL = "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run/agents"
"""Default agent service base URL for executing code and managing agents."""

DEFAULT_BENCHMARK_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
"""Default benchmark service base URL for accessing task definitions and files."""

DEFAULT_VERIFICATION_URL = (
    "https://shortcut-longdev--prod-verification-api-verification-api.modal.run"
)
"""Default verification service base URL for programmatic verification."""

DEFAULT_API_URL = "https://pr-sc-2442.shortcut.ai"
"""Default spreadsheet API URL (frontend)."""

# =============================================================================
# Authentication
# =============================================================================

DEFAULT_BEARER_TOKEN = getuser()
"""Default authentication bearer token for API requests."""

# =============================================================================
# Timeouts (in seconds)
# =============================================================================

DEFAULT_TIMEOUT = 60.0
"""Default request timeout in seconds for HTTP requests."""

SESSION_TIMEOUT = 180.0
"""Session creation timeout in seconds (includes browser startup)."""

DEFAULT_CODE_EXECUTION_TIMEOUT = 300
"""Default timeout in seconds for JavaScript code execution (5 minutes)."""

DEFAULT_CHECKPOINT_RESTORE_TIMEOUT = 300
"""Default timeout in seconds for checkpoint restore operations (5 minutes)."""

SESSION_READY_TIMEOUT = 120
"""Default timeout in seconds for waiting for a session to become ready."""

SESSION_READY_POLL_INTERVAL = 5.0
"""Default polling interval in seconds for checking session readiness."""

# =============================================================================
# Retry Configuration
# =============================================================================

DEFAULT_MAX_RETRIES = 3
"""Maximum number of retry attempts for transient errors."""

DEFAULT_RETRY_MIN_WAIT = 2.0
"""Minimum wait time between retries in seconds."""

DEFAULT_RETRY_MAX_WAIT = 10.0
"""Maximum wait time between retries in seconds."""

# =============================================================================
# Connection Limits
# =============================================================================

DEFAULT_MAX_CONNECTIONS = 10
"""Maximum number of concurrent HTTP connections."""

# =============================================================================
# Spreadsheet Types
# =============================================================================

SPREADSHEET_TYPE_SPREADJS = "spreadjs"
"""SpreadJS spreadsheet type identifier."""

SPREADSHEET_TYPE_EXCEL = "excel"
"""Excel spreadsheet type identifier."""

DEFAULT_SPREADSHEET_TYPE = SPREADSHEET_TYPE_SPREADJS
"""Default spreadsheet type for new sessions."""

# =============================================================================
# Session Configuration
# =============================================================================

DEFAULT_USE_PROXY = True
"""Default setting for using session_api proxy URLs for agent communication."""

DEFAULT_SANDBOX_TIMEOUT = 12 * 60 * 60  # 12 hours
"""Default sandbox lifetime timeout in seconds (Modal sandbox timeout)."""

DEFAULT_SANDBOX_CPU = 3
"""Default CPU cores for sandbox (3 cores needed for browser)."""

DEFAULT_SANDBOX_MEMORY = 2048
"""Default memory in MB for sandbox."""

# =============================================================================
# Environment Variable Configuration
# =============================================================================

ENV_PREFIX = "SHEET_ENV_"
"""Prefix for environment variables used to configure the SDK."""

ENV_FILE = ".env"
"""Default .env file name for loading configuration."""

# =============================================================================
# Internal Constants (used by SDK implementation)
# =============================================================================


# Status Enums
class ExecutionStatus(str, Enum):
    """Execution status values for tool results."""

    SUCCESS = "SUCCESS"
    ERROR = "ERROR"


class SessionStatus(str, Enum):
    """Session status values."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    STARTING = "starting"
    FAILED = "failed"


# Status values (kept for backward compatibility)
STATUS_SUCCESS = ExecutionStatus.SUCCESS.value
STATUS_ERROR = ExecutionStatus.ERROR.value
SESSION_STATUS_ACTIVE = SessionStatus.ACTIVE.value

# HTTP status codes
HTTP_STATUS_TIMEOUT = 408

# File extensions
FILE_EXTENSION_XLSX = ".xlsx"

# File upload
DEFAULT_OUTPUT_FILENAME = "output.xlsx"

# Timeouts
DEFAULT_CONNECT_TIMEOUT = 10.0
DEFAULT_DOWNLOAD_TIMEOUT = 30.0
DEFAULT_POLL_INTERVAL = 1.0
DEFAULT_POLL_REQUEST_TIMEOUT = 10.0

# Retry
RETRY_MULTIPLIER = 1

# Validation limits
MIN_TIMEOUT = 1.0
MAX_TIMEOUT = 600.0
MIN_SESSION_TIMEOUT = 30.0
MAX_SESSION_TIMEOUT = 600.0
MIN_CONNECTIONS = 1
MAX_CONNECTIONS = 100
MIN_RETRIES = 0
MAX_RETRIES = 10
MIN_RETRY_WAIT = 0.1
RETRY_MIN_WAIT_UPPER_BOUND = 30.0
RETRY_MAX_WAIT_LOWER_BOUND = 1.0
RETRY_MAX_WAIT_UPPER_BOUND = 60.0

# Logging
LOG_CHAR_LIMIT = 200

# Encoding
ENV_FILE_ENCODING = "utf-8"
