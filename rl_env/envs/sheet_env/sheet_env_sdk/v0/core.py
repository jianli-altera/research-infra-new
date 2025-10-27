"""Core SpreadsheetEnv class combining all functionality."""

import logging
import uuid
from typing import List, Optional

from sheet_env_sdk.config import Config
from sheet_env_sdk.clients import (
    BenchmarkClient,
    VerificationClient,
    AgentClient,
    SheetSessionClient,
)
from sheet_env_sdk.v0.session import SessionMixin
from sheet_env_sdk.v0.execution import ExecutionMixin
from sheet_env_sdk.v0.verification import VerificationMixin

logger = logging.getLogger(__name__)


class SpreadsheetEnv(SessionMixin, ExecutionMixin, VerificationMixin):
    """High-level environment for interacting with spreadsheet sessions.

    This class combines all four backend services:
    1. Benchmark - Task information
    2. Verification - Output verification
    3. Agent - Code execution
    4. Session - Session management

    Args:
        initial_file_path: Path to initial/template file (URL or relative path)
        config: Optional Config object (defaults created if not provided)
        spreadsheet_type: Type of spreadsheet ("spreadjs" or "excel")
        session_id: Session identifier (auto-generated if not provided)
        use_proxy: If True, use session_api proxy (default)
    """

    def __init__(
        self,
        initial_file_path: Optional[str] = None,
        *,
        config: Optional[Config] = None,
        spreadsheet_type: str = "spreadjs",
        session_id: Optional[str] = None,
        use_proxy: bool = True,
        # Legacy parameters for backward compatibility
        session_base_url: Optional[str] = None,
        agent_base_url: Optional[str] = None,
        benchmark_base_url: Optional[str] = None,
        verification_base_url: Optional[str] = None,
        bearer_token: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ):
        """Initialize the spreadsheet environment."""

        # Handle configuration
        if config is None:
            # Create config from legacy parameters or defaults
            config_kwargs = {}
            if bearer_token:
                config_kwargs["bearer_token"] = bearer_token
            if session_base_url:
                config_kwargs["session_url"] = session_base_url
            if agent_base_url:
                config_kwargs["agent_url"] = agent_base_url
            if benchmark_base_url:
                config_kwargs["benchmark_url"] = benchmark_base_url
            if verification_base_url:
                config_kwargs["verification_url"] = verification_base_url
            if timeout_seconds:
                config_kwargs["default_timeout"] = float(timeout_seconds)

            config = Config(**config_kwargs)

        self.config = config
        self.initial_file_path = initial_file_path
        self.session_id = session_id or f"env-{uuid.uuid4().hex[:8]}"
        self.spreadsheet_type = spreadsheet_type
        self.use_proxy = use_proxy

        # Initialize clients
        self.session_client = SheetSessionClient(
            base_url=str(self.config.session_url),
            bearer_token=self.config.bearer_token,
            timeout=self.config.session_timeout,
            max_connections=self.config.max_connections,
            max_retries=self.config.max_retries,
            retry_min_wait=self.config.retry_min_wait,
            retry_max_wait=self.config.retry_max_wait,
        )

        self.agent_client = AgentClient(
            base_url=str(self.config.agent_url),
            bearer_token=self.config.bearer_token,
            timeout=self.config.default_timeout,
            max_connections=self.config.max_connections,
            max_retries=self.config.max_retries,
            retry_min_wait=self.config.retry_min_wait,
            retry_max_wait=self.config.retry_max_wait,
        )

        self.benchmark_client = BenchmarkClient(
            base_url=str(self.config.benchmark_url),
            bearer_token=self.config.bearer_token,
            timeout=self.config.default_timeout,
            max_connections=self.config.max_connections,
            max_retries=self.config.max_retries,
            retry_min_wait=self.config.retry_min_wait,
            retry_max_wait=self.config.retry_max_wait,
        )

        self.verification_client = VerificationClient(
            base_url=str(self.config.verification_url),
            bearer_token=self.config.bearer_token,
            timeout=300.0,  # Longer timeout for verification
            max_connections=self.config.max_connections,
            max_retries=self.config.max_retries,
            retry_min_wait=self.config.retry_min_wait,
            retry_max_wait=self.config.retry_max_wait,
        )

        # Session state
        self._session_ready = False
        self._tool_call_sequence: List[str] = []
        self.tunnel_url: Optional[str] = None

    @property
    def tool_call_sequence(self) -> List[str]:
        """Get the sequence of tool call IDs (read-only).

        Returns:
            List of tool call IDs in execution order
        """
        return self._tool_call_sequence.copy()

    async def close(self):
        """Close all HTTP clients and release resources."""
        await self.session_client.close()
        await self.agent_client.close()
        await self.benchmark_client.close()
        await self.verification_client.close()

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
