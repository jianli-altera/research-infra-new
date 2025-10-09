"""
CutletSession - Manages individual session lifecycle and heartbeats

Each CutletSession is responsible for:
- Starting/stopping a single spreadsheet session
- Sending session lease heartbeats
- Cleaning up when session is removed
"""

import asyncio
import logging

import httpx

logger = logging.getLogger(__name__)


class CutletSession:
    """
    Monitors a single Excel session (like a pod controller in k8s)
    Handles session heartbeat and lifecycle
    """

    def __init__(
        self,
        session_id: str,
        session_info: dict,
        api_server_url: str,
        vm_id: str,
        lease_interval: int = 10,
    ):
        self.session_id = session_id
        self.session_info = session_info
        self.api_server_url = api_server_url
        self.vm_id = vm_id
        self.lease_interval = lease_interval
        self.client = httpx.AsyncClient(timeout=30.0)
        self.running = False

        logger.info(
            f"CutletSession created for {session_id} (type: {session_info.get('spreadsheet_type', 'excel')})"
        )

    async def start(self):
        """Start monitoring this session"""
        if self.running:
            logger.warning(f"CutletSession for {self.session_id} already running")
            return

        logger.info(f"Starting session {self.session_id}...")
        self.running = True

        # TODO:
        # - Launch Excel process
        # - Load spreadsheet
        # - Initialize controllers
        # - Connect to agent SSE endpoint
        # For MVP, we just track it and send heartbeats

        # Start heartbeat loop and await it (blocking until stopped)
        await self._heartbeat_loop()

    async def stop(self):
        """Stop monitoring this session"""
        if not self.running:
            return

        logger.info(f"Stopping session {self.session_id}...")
        self.running = False

        # The heartbeat loop will exit when it sees running=False
        # No need to cancel task since we're awaiting _heartbeat_loop() directly

        # TODO:
        # - Gracefully close Excel
        # - Save state
        # - Cleanup resources

        await self.client.aclose()
        logger.info(f"Session {self.session_id} stopped")

    async def _heartbeat_loop(self):
        """Send session lease heartbeats"""
        logger.info(
            f"Session {self.session_id} heartbeat loop started (every {self.lease_interval}s)"
        )

        while self.running:
            try:
                await self._send_lease()
            except Exception as e:
                logger.error(f"Error sending lease for session {self.session_id}: {e}")

            await asyncio.sleep(self.lease_interval)

    async def _send_lease(self):
        """Send lightweight session lease (PUT /internal/v1/sessionss/{session_id}/lease)"""
        try:
            response = await self.client.put(
                f"{self.api_server_url}/internal/v1/sessionss/{self.session_id}/lease"
            )
            response.raise_for_status()
            logger.debug(f"Session lease sent for {self.session_id}")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                logger.warning(
                    f"Session {self.session_id} not found - stopping monitor"
                )
                await self.stop()
            else:
                logger.error(f"Failed to send session lease for {self.session_id}: {e}")
        except Exception as e:
            logger.error(f"Error sending session lease for {self.session_id}: {e}")
