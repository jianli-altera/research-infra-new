"""Session management operations for SpreadsheetEnv."""

import logging
from typing import Any, Dict, Optional

from sheet_env_sdk.exceptions import SessionError
from sheet_env_sdk.models import ClientToolResult, ToolCallContent

logger = logging.getLogger(__name__)


class SessionMixin:
    """Mixin providing session management methods."""

    async def setup(
        self,
        timeout_seconds: int = 120,
        poll_seconds: float = 5.0,
        *,
        vm_id: Optional[str] = None,
        api_url: Optional[str] = None,
        agent_url: Optional[str] = None,
    ) -> bool:
        """Set up the environment by creating a session and waiting for it to be ready.

        Args:
            timeout_seconds: Maximum time to wait for session to be ready
            poll_seconds: Polling interval for readiness checks
            vm_id: Optional VM ID to pin the session to
            api_url: Optional spreadsheet API URL (defaults to config)
            agent_url: Optional agent URL (defaults to config)

        Returns:
            True if setup successful, False otherwise

        Raises:
            SessionError: If session creation fails
        """
        return await self.start_session(
            timeout_seconds=timeout_seconds,
            poll_seconds=poll_seconds,
            vm_id=vm_id,
            api_url=api_url or str(self.config.api_url),
            agent_url=agent_url or str(self.config.agent_url),
        )

    async def start_session(
        self,
        timeout_seconds: int = 120,
        poll_seconds: float = 5.0,
        *,
        vm_id: Optional[str] = None,
        api_url: Optional[str] = None,
        agent_url: Optional[str] = None,
    ) -> bool:
        """Create a new spreadsheet session and wait for it to be ready.

        Args:
            timeout_seconds: Maximum time to wait for session
            poll_seconds: Polling interval
            vm_id: Optional VM ID to pin to
            api_url: Spreadsheet API URL
            agent_url: Agent service URL

        Returns:
            True if session started and ready, False otherwise
        """
        try:
            # Prepare init_file_url if we have an initial_file_path
            init_file_url = None
            if self.initial_file_path:
                if self.initial_file_path.startswith("http"):
                    init_file_url = self.initial_file_path
                else:
                    init_file_url = self.benchmark_client.get_file_url(self.initial_file_path)

            # Create session
            response = await self.session_client.create_session(
                session_id=self.session_id,
                spreadsheet_type=self.spreadsheet_type,
                init_file_url=init_file_url,
                api_url=api_url or str(self.config.api_url),
                agent_url=agent_url or str(self.config.agent_url),
                vm_id=vm_id,
                use_proxy=self.use_proxy,
                timeout=self.config.sandbox_timeout,
                cpu=self.config.sandbox_cpu,
                memory=self.config.sandbox_memory,
            )

            logger.info(f"Session created: {self.session_id}")

            # Store tunnel_url if available
            if "tunnel_url" in response:
                self.tunnel_url = response["tunnel_url"]
                logger.debug(f"Tunnel URL stored: {self.tunnel_url}")

            # Update agent client base URL if proxy URL is returned
            if "agent_url" in response:
                self.agent_client.base_url = response["agent_url"]
                logger.info(f"Agent client updated to proxy URL: {response['agent_url']}")

        except Exception as e:
            logger.error(f"Failed to start session: {e}")
            raise SessionError(f"Failed to start session: {str(e)}") from e

        # Wait for session to be ready
        if timeout_seconds > 0:
            ready = await self.session_client.wait_for_ready(
                self.session_id,
                timeout_seconds=timeout_seconds,
                poll_interval=poll_seconds,
            )

            if not ready:
                logger.error("Session did not become ready in time")
                return False

        self._session_ready = True
        return True

    async def stop_session(self) -> ClientToolResult:
        """Stop the session by deleting it.

        Returns:
            ClientToolResult with status
        """
        try:
            success = await self.session_client.delete_session(self.session_id)

            if success:
                logger.info(f"Session {self.session_id} stopped")
                self._session_ready = False
                return ClientToolResult(
                    content=ToolCallContent(
                        status="SUCCESS",
                        detail="Session deleted successfully",
                        logs=[],
                    )
                )
            else:
                return ClientToolResult(
                    content=ToolCallContent(
                        status="ERROR",
                        detail="Failed to delete session",
                        logs=[],
                    )
                )

        except Exception as e:
            logger.error(f"Failed to stop session: {e}")
            return ClientToolResult(
                content=ToolCallContent(
                    status="ERROR",
                    detail=f"Exception during stop: {str(e)}",
                    logs=[],
                )
            )

    async def teardown(self) -> ClientToolResult:
        """Alias for stop_session for backward compatibility."""
        return await self.stop_session()

    async def get_session(self) -> Optional[Dict[str, Any]]:
        """Get the current session details.

        Returns:
            Session dict or None if not found
        """
        session = await self.session_client.get_session(self.session_id)
        return session.model_dump() if session else None
