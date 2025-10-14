"""
ExcelSession - Manages a single Excel session lifecycle

Responsibilities:
- Session state tracking and heartbeat
- Session configuration
- Interaction with API server
"""

import asyncio
import logging
import time
from typing import Optional

import httpx

from cutlet.libs.config import SessionConfig

logger = logging.getLogger(__name__)


class ExcelSession:
    """
    Manages a single Excel session's lifecycle and status reporting
    """

    def __init__(
        self,
        config: SessionConfig,
        http_client: httpx.AsyncClient,
        api_server_url: str,
    ):
        self.config = config
        self.session_id = config.session_id
        self._http_client = http_client
        self._api_server_url = api_server_url

        # State tracking
        self.start_time = time.time()
        self.state = "request_accepted"
        self.actor_id: Optional[str] = None

        # Heartbeat
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._heartbeat_interval = 10  # seconds

        logger.info(f"ExcelSession {self.session_id}: Created")

    def assign_to_actor(self, actor_id: str):
        """Assign this session to an actor"""
        self.actor_id = actor_id
        logger.info(f"ExcelSession {self.session_id}: Assigned to {actor_id}")

    def start_heartbeat(self):
        """Start sending session heartbeats to API server"""
        if self._heartbeat_task and not self._heartbeat_task.done():
            logger.warning(
                f"ExcelSession {self.session_id}: Heartbeat task already running"
            )
            return

        self._heartbeat_task = asyncio.create_task(
            self._heartbeat_loop(),
            name=f"session-heartbeat-{self.session_id}",
        )
        logger.info(f"ExcelSession {self.session_id}: Started heartbeat")

    async def stop_heartbeat(self):
        """Stop sending session heartbeats"""
        if self._heartbeat_task and not self._heartbeat_task.done():
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
            logger.info(f"ExcelSession {self.session_id}: Stopped heartbeat")
        self._heartbeat_task = None

    def set_state(self, state: str):
        """Update session state"""
        old_state = self.state
        self.state = state
        if old_state != state:
            logger.info(f"ExcelSession {self.session_id}: State {old_state} -> {state}")

    def get_duration(self) -> float:
        """Get session duration in seconds"""
        return time.time() - self.start_time

    async def _heartbeat_loop(self):
        """Send periodic heartbeats for the session"""
        while True:
            try:
                await self._send_heartbeat()
                await asyncio.sleep(self._heartbeat_interval)
            except asyncio.CancelledError:
                logger.debug(
                    f"ExcelSession {self.session_id}: Heartbeat loop cancelled"
                )
                break
            except Exception as e:
                logger.error(
                    f"ExcelSession {self.session_id}: Error in heartbeat loop: {e}",
                    exc_info=True,
                )
                await asyncio.sleep(self._heartbeat_interval)

    async def _send_heartbeat(self):
        """Send a single session heartbeat to API server"""
        try:
            payload = {
                "session_step": self.state,  # Changed from "status" to "session_step"
                "metadata": {
                    "actor_id": self.actor_id,
                    "duration": self.get_duration(),
                },
            }

            response = await self._http_client.put(
                f"{self._api_server_url}/internal/v1/sessions/{self.session_id}/lease",
                json=payload,
            )
            response.raise_for_status()

            logger.debug(f"ExcelSession {self.session_id}: Heartbeat sent")

        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                logger.warning(
                    f"ExcelSession {self.session_id}: Session not found on server (404)"
                )
            else:
                logger.warning(
                    f"ExcelSession {self.session_id}: Failed to send heartbeat: {e}"
                )
        except Exception as e:
            logger.warning(
                f"ExcelSession {self.session_id}: Failed to send heartbeat: {e}"
            )
