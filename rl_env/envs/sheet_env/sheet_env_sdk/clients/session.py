"""Client for sheet session management."""

import asyncio
import logging
import time
from typing import Any, Dict, Optional

import httpx

from sheet_env_sdk import constants
from sheet_env_sdk.clients.base import BaseHTTPClient
from sheet_env_sdk.exceptions import SessionError
from sheet_env_sdk.models import SessionCreateRequest, SessionInfo

logger = logging.getLogger(__name__)


class SheetSessionClient(BaseHTTPClient):
    """Client for sheet session management.

    Handles:
    - Creating new spreadsheet sessions
    - Getting session status
    - Deleting sessions
    - Downloading checkpoints (SpreadJS only)
    """

    async def create_session(
        self,
        session_id: str,
        spreadsheet_type: str,
        init_file_url: Optional[str] = None,
        vm_id: Optional[str] = None,
        api_url: str = constants.DEFAULT_API_URL,
        agent_url: str = constants.DEFAULT_AGENT_URL,
        use_proxy: bool = constants.DEFAULT_USE_PROXY,
        timeout: int = constants.DEFAULT_SANDBOX_TIMEOUT,
        cpu: int = constants.DEFAULT_SANDBOX_CPU,
        memory: int = constants.DEFAULT_SANDBOX_MEMORY,
    ) -> Dict[str, Any]:
        """Create a new spreadsheet session.

        Args:
            session_id: Unique session identifier
            spreadsheet_type: Type of spreadsheet ("spreadjs" or "excel")
            init_file_url: Optional URL to initial spreadsheet file
            vm_id: Optional VM ID to pin the session to
            api_url: Spreadsheet API URL (frontend)
            agent_url: Agent service URL (backend)
            use_proxy: If True, use session_api proxy URLs for agent communication
            timeout: Sandbox lifetime in seconds (default: 12 hours)
            cpu: CPU cores for sandbox (default: 3)
            memory: Memory in MB for sandbox (default: 2048)

        Returns:
            Dict containing:
                - session_id: Created session ID
                - status: Session status
                - tunnel_url: Direct tunnel URL (if available)
                - agent_url: Agent URL to use (proxy or direct)
                - vm_id: VM ID hosting the session

        Raises:
            SessionError: If session creation fails
        """
        logger.info(f"Creating session {session_id} (type={spreadsheet_type}, use_proxy={use_proxy}, timeout={timeout}s)")

        # Build request payload
        request = SessionCreateRequest(
            session_id=session_id,
            spreadsheet_type=spreadsheet_type,
            init_file_url=init_file_url,
            vm_id=vm_id,
            api_url=api_url,
            agent_url=agent_url,
            use_proxy=use_proxy,
            timeout=timeout,
            cpu=cpu,
            memory=memory,
        )

        try:
            response = await self._post("sessions", json=request.model_dump(exclude_none=True))
            data = response.json()

            logger.info(
                f"Session {session_id} created successfully "
                f"(vm_id={data.get('vm_id')}, status={data.get('status')})"
            )

            return data

        except Exception as e:
            logger.error(f"Failed to create session {session_id}: {e}")
            raise SessionError(
                f"Failed to create session {session_id}: {str(e)}"
            ) from e

    async def get_session(self, session_id: str) -> Optional[SessionInfo]:
        """Get session details.

        Args:
            session_id: Session identifier

        Returns:
            SessionInfo object with session details, or None if not found
        """
        logger.debug(f"Getting session {session_id}")

        try:
            response = await self._get(f"sessions/{session_id}")
            data = response.json()

            return SessionInfo(**data)

        except Exception as e:
            logger.warning(f"Failed to get session {session_id}: {e}")
            return None

    async def delete_session(self, session_id: str) -> bool:
        """Delete a session.

        Args:
            session_id: Session identifier

        Returns:
            True if deletion successful, False otherwise
        """
        logger.info(f"Deleting session {session_id}")

        try:
            response = await self._delete(f"sessions/{session_id}")
            logger.info(f"Session {session_id} deleted successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to delete session {session_id}: {e}")
            return False

    async def wait_for_ready(
        self,
        session_id: str,
        timeout_seconds: int = constants.SESSION_READY_TIMEOUT,
        poll_interval: float = constants.SESSION_READY_POLL_INTERVAL,
    ) -> bool:
        """Wait for session to become ready.

        Args:
            session_id: Session identifier
            timeout_seconds: Maximum time to wait
            poll_interval: Time between status checks

        Returns:
            True if session is ready, False if timeout

        Raises:
            SessionError: If session not found
        """
        start_time = time.time()
        deadline = start_time + timeout_seconds
        attempt = 0

        # Calculate how many attempts to wait before logging progress (~30 seconds)
        progress_log_interval = max(1, int(30.0 / poll_interval))

        logger.info(
            f"Waiting for session {session_id} to become ready "
            f"(timeout: {timeout_seconds}s, poll_interval: {poll_interval}s)"
        )

        while time.time() < deadline:
            attempt += 1
            elapsed = time.time() - start_time
            remaining = deadline - time.time()

            # Log progress every ~30 seconds to avoid log spam
            if attempt % progress_log_interval == 0:
                progress_pct = (elapsed / timeout_seconds * 100) if timeout_seconds > 0 else 0
                logger.info(
                    f"Still waiting for session {session_id}: {elapsed:.1f}s elapsed "
                    f"({progress_pct:.1f}% of {timeout_seconds}s timeout), attempt #{attempt}"
                )
            else:
                logger.debug(
                    f"Session readiness check attempt {attempt} "
                    f"(elapsed: {elapsed:.1f}s, remaining: {remaining:.1f}s)"
                )

            try:
                session = await self.get_session(session_id)

                if not session:
                    raise SessionError(f"Session {session_id} not found")

                if session.is_ready:
                    logger.info(
                        f"✓ Session {session_id} is ready after {elapsed:.1f}s "
                        f"({attempt} attempts)"
                    )
                    return True

                # Log current state at debug level
                logger.debug(
                    f"Session not ready - status: {session.status}, alive: {session.is_alive}, "
                    f"vm_id: {session.vm_id}. Retrying in {poll_interval}s..."
                )

            except SessionError:
                raise  # Re-raise session not found errors

            except Exception as e:
                logger.warning(
                    f"Error checking session status (attempt {attempt}): {e}. "
                    f"Retrying in {poll_interval}s..."
                )

            await asyncio.sleep(poll_interval)

        # Timeout occurred
        elapsed = time.time() - start_time
        logger.error(
            f"✗ Session {session_id} did not become ready after {elapsed:.1f}s "
            f"({attempt} attempts)"
        )
        return False

    async def get_checkpoint(
        self,
        session_id: str,
        use_proxy: bool = constants.DEFAULT_USE_PROXY,
    ) -> Optional[bytes]:
        """Download the current checkpoint file from the session.

        NOTE: This is only supported for SpreadJS sessions.

        Args:
            session_id: Session identifier
            use_proxy: If True, use session_api proxy (default). If False, use direct tunnel URL.

        Returns:
            Checkpoint file bytes (Excel file), or None if download fails
        """
        logger.info(
            f"Downloading checkpoint for session {session_id} (use_proxy={use_proxy})"
        )

        try:
            if use_proxy:
                # Use proxy route through session API
                url = f"{self.base_url}/sessions/{session_id}/download_checkpoint"
                logger.debug(f"Using session API proxy at {url}")
                response = await self._post(f"sessions/{session_id}/download_checkpoint")

            else:
                # Direct tunnel access (fallback)
                session = await self.get_session(session_id)

                if not session or not session.tunnel_url:
                    logger.error(
                        f"Cannot use direct access: tunnel URL not available for {session_id}"
                    )
                    return None

                url = f"{session.tunnel_url}/sessions/{session_id}/download_checkpoint"
                logger.debug(f"Using direct tunnel URL at {url}")

                # Make direct request (not through base client)
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(url, headers=self.headers)
                    response.raise_for_status()

            logger.info(f"Checkpoint downloaded successfully ({len(response.content)} bytes)")
            return response.content

        except Exception as e:
            logger.error(f"Failed to download checkpoint for {session_id}: {e}")
            return None
