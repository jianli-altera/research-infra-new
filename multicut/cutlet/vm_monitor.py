"""
VMMonitor - Manages VM health and spawns SessionMonitors

The VMMonitor is responsible for:
- Sending VM lease heartbeats
- Watching for session assignments via SSE
- Spawning/stopping SessionMonitor instances in separate threads
- Cleaning up on shutdown

Since Excel COM operations release the GIL, SessionMonitors run in
separate threads via ThreadPoolExecutor to avoid blocking the VMMonitor.
"""

import asyncio
import json
import logging
import random
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Optional

import httpx

from multicut.cutlet.session_monitor import SessionMonitor

logger = logging.getLogger(__name__)


class VMMonitor:
    """
    VM Monitor - manages VM health and spawns SessionMonitors
    Like kubelet in k8s: manages the node and spawns pod controllers

    SessionMonitors run in separate threads to avoid blocking the VMMonitor.
    Excel COM operations release the GIL, making threads effective.
    """

    def __init__(
        self,
        api_server_url: str,
        vm_id: str,
        vm_lease_interval: int = 10,  # 10 seconds (k8s uses 10s for node lease)
        session_lease_interval: int = 10,  # 10 seconds
        max_workers: Optional[int] = None,  # None = unlimited threads
    ):
        self.api_server_url = api_server_url.rstrip("/")
        self.vm_id = vm_id
        self.vm_lease_interval = vm_lease_interval
        self.session_lease_interval = session_lease_interval

        self.client = httpx.AsyncClient(timeout=30.0)
        self.session_monitors: Dict[
            str, SessionMonitor
        ] = {}  # session_id -> SessionMonitor
        self.session_monitor_lock = (
            asyncio.Lock()
        )  # Thread-safety for monitor operations
        self.thread_pool: Optional[ThreadPoolExecutor] = None
        self.max_workers = max_workers
        self.running = False

        logger.info(f"VMMonitor initialized for VM {vm_id}")
        logger.info(f"API Server: {api_server_url}")
        logger.info(
            f"Max workers for session monitors: {max_workers if max_workers else 'unlimited'}"
        )

    async def start(self):
        """Start the VM monitor"""
        logger.info("Starting VM monitor...")
        self.running = True

        # Initialize thread pool for SessionMonitors
        self.thread_pool = ThreadPoolExecutor(max_workers=self.max_workers)
        worker_count = self.max_workers if self.max_workers else "unlimited"
        logger.info(f"ThreadPoolExecutor initialized with {worker_count} workers")

        # Start background tasks
        tasks = [
            asyncio.create_task(self._vm_heartbeat_loop(), name="vm_heartbeat"),
            asyncio.create_task(self._watch_sessions(), name="watch_sessions"),
        ]

        try:
            await asyncio.gather(*tasks)
        except Exception as e:
            logger.error(f"Error in VM monitor: {e}", exc_info=True)
        finally:
            self.running = False
            await self.cleanup()

    async def cleanup(self):
        """Cleanup on shutdown"""
        logger.info("Shutting down VM monitor...")

        # Stop all session monitors
        async with self.session_monitor_lock:
            for session_id, monitor in list(self.session_monitors.items()):
                logger.info(f"Stopping session monitor for {session_id}")
                await monitor.stop()

        # Shutdown thread pool
        if self.thread_pool:
            logger.info("Shutting down thread pool...")
            self.thread_pool.shutdown(wait=True, cancel_futures=True)

        await self.client.aclose()

    # ============================================================================
    # VM Heartbeat (like kubelet node lease)
    # ============================================================================

    async def _vm_heartbeat_loop(self):
        """Send VM lease heartbeats (like kubelet node lease updates)"""
        logger.info(f"Starting VM heartbeat loop (every {self.vm_lease_interval}s)")

        while self.running:
            try:
                await self._send_vm_lease()
            except Exception as e:
                logger.error(f"Error sending VM lease: {e}")

            await asyncio.sleep(self.vm_lease_interval)

    async def _send_vm_lease(self):
        """Send lightweight VM lease (POST /vms/{vm_id}/lease)"""
        try:
            response = await self.client.post(
                f"{self.api_server_url}/vms/{self.vm_id}/lease"
            )
            response.raise_for_status()
            logger.debug(f"VM lease sent for {self.vm_id}")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                logger.warning(
                    f"VM {self.vm_id} not found in API server - may need to register"
                )
            else:
                logger.error(f"Failed to send VM lease: {e}")
        except Exception as e:
            logger.error(f"Error sending VM lease: {e}")

    # ============================================================================
    # Session Management (like kubelet manages pods)
    # ============================================================================

    async def _watch_sessions(self):
        """
        Watch for sessions assigned to this VM (like kubelet watches for pods)

        In k8s: kubelet watches API server for pods scheduled to this node via SSE/chunked HTTP
        Here: cutlet uses SSE watch endpoint for sessions placed on this VM

        Scheduler makes placement decision by creating session with vm_id=this VM
        """
        logger.info("Starting session watch (SSE streaming)...")

        while self.running:
            try:
                await self._watch_session_stream()
            except Exception as e:
                logger.error(f"Error in session watch stream: {e}", exc_info=True)
                # Reconnect after error
                jitter = random.uniform(1, 4)
                await asyncio.sleep(2 + jitter)

    async def _watch_session_stream(self):
        """
        Connect to SSE watch endpoint and process session events
        Like k8s watch API using chunked HTTP streaming
        """
        logger.info(f"Connecting to watch stream for VM {self.vm_id}...")

        async with self.client.stream(
            "GET",
            f"{self.api_server_url}/sessions/watch",
            params={"vm_id": self.vm_id},
            timeout=None,  # No timeout for long-lived connection
        ) as response:
            response.raise_for_status()
            logger.info(f"Connected to watch stream for VM {self.vm_id}")

            # Process SSE events
            async for line in response.aiter_lines():
                if not self.running:
                    break

                # SSE format: "data: {...}\n\n"
                if line.startswith("data: "):
                    event_json = line[6:]  # Remove "data: " prefix
                    try:
                        event = json.loads(event_json)
                        await self._handle_watch_event(event)
                    except Exception as e:
                        logger.error(f"Failed to parse watch event: {e}")

    async def _handle_watch_event(self, event: dict):
        """
        Handle a watch event (ADDED, MODIFIED, DELETED)
        Like kubelet's pod event handler - spawns SessionMonitors for new sessions
        """
        event_type = event.get("type")
        session_data = event.get("object", {})
        session_id = session_data.get("session_id")

        if not session_id:
            logger.warning(f"Watch event missing session_id: {event}")
            return

        logger.info(f"Watch event: {event_type} for session {session_id}")

        if event_type == "ADDED":
            # New session assigned to this VM - spawn SessionMonitor
            if session_data.get("status") in ["creating", "active", "idle"]:
                async with self.session_monitor_lock:
                    if session_id not in self.session_monitors:
                        await self._spawn_session_monitor(session_id, session_data)

        elif event_type == "MODIFIED":
            # Session state changed
            if session_data.get("status") in ["creating", "active", "idle"]:
                # Ensure monitor exists (might have been created elsewhere)
                async with self.session_monitor_lock:
                    if session_id not in self.session_monitors:
                        await self._spawn_session_monitor(session_id, session_data)
            else:
                # Session should stop
                async with self.session_monitor_lock:
                    if session_id in self.session_monitors:
                        await self._stop_session_monitor(session_id)

        elif event_type == "DELETED":
            # Session removed - stop SessionMonitor
            async with self.session_monitor_lock:
                if session_id in self.session_monitors:
                    await self._stop_session_monitor(session_id)

    async def _spawn_session_monitor(self, session_id: str, session_info: dict):
        """
        Spawn a new SessionMonitor for this session in a separate thread.
        Like kubelet spawning a pod controller.

        NOTE: This method should be called within session_monitor_lock context.
        """
        logger.info(f"Spawning SessionMonitor for {session_id} in separate thread")

        try:
            # Create SessionMonitor instance
            monitor = SessionMonitor(
                session_id=session_id,
                session_info=session_info,
                api_server_url=self.api_server_url,
                vm_id=self.vm_id,
                lease_interval=self.session_lease_interval,
            )

            # Start the monitor in a thread (non-blocking)
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                self.thread_pool,
                lambda: asyncio.run(monitor.start()),
            )

            # Track the monitor object
            self.session_monitors[session_id] = monitor

            logger.info(f"SessionMonitor spawned for {session_id}")

        except Exception as e:
            logger.error(
                f"Failed to spawn SessionMonitor for {session_id}: {e}", exc_info=True
            )

    async def _stop_session_monitor(self, session_id: str):
        """
        Stop a SessionMonitor.
        Like kubelet stopping a pod controller.

        NOTE: This method should be called within session_monitor_lock context.
        """
        logger.info(f"Stopping SessionMonitor for {session_id}")

        try:
            if session_id in self.session_monitors:
                monitor = self.session_monitors[session_id]

                # Stop the monitor
                await monitor.stop()

                # Remove from tracking
                del self.session_monitors[session_id]

                logger.info(f"SessionMonitor stopped for {session_id}")

        except Exception as e:
            logger.error(
                f"Failed to stop SessionMonitor for {session_id}: {e}", exc_info=True
            )
