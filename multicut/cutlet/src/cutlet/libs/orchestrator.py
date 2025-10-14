"""
Cutlet - Main orchestrator for VM node agent

The Cutlet is the central orchestrator responsible for:
- Receiving SSE events from API server
- Distributing events to components via internal event bus
- Managing component lifecycle
- Coordinating between ExcelPool, Updator, and Heartbeat
"""

import asyncio
import json
import logging
import random

import httpx
from appium.webdriver.appium_service import AppiumService

from cutlet.libs.cloud_metadata import get_vm_metadata
from cutlet.libs.config import CutletConfig, ExcelPoolConfig, SessionConfig
from cutlet.libs.constants import HEARTBEAT_INTERVAL
from cutlet.libs.events import EventType
from cutlet.libs.excel_pool import ExcelPool
from cutlet.libs.updator import Updator
from cutlet.libs.version import __version__

logger = logging.getLogger(__name__)


class Cutlet:
    """
    Main orchestrator for the VM node agent
    Receives SSE events and distributes to components
    """

    def __init__(self, config: CutletConfig):
        self.config = config
        self.vm_id = config.vm_id

        # Get VM metadata (instance_type, region, etc.)
        self.vm_metadata = get_vm_metadata()
        logger.info(f"VM metadata: {self.vm_metadata}")

        # HTTP client for SSE and heartbeat
        self.client = httpx.AsyncClient(timeout=30.0)

        # Components
        # Create ExcelPoolConfig from CutletConfig
        pool_config = ExcelPoolConfig(
            max_pool_size=config.max_pool_size,
            work_dir=config.work_dir,
            api_server_url=config.api_server_url,
        )
        self.excel_pool = ExcelPool(config=pool_config)

        # Updator for code updates and restarts
        self.updator = Updator(
            git_repo_path=config.git_repo_path,
        )

        # AppiumService for WinAppDriver
        self.appium_service = None

        # State
        self.running = False
        self.should_restart = False

        logger.info(f"Cutlet v{__version__} initialized for VM {config.vm_id}")
        logger.info(f"API Server: {config.api_server_url}")

    async def start(self):
        """Start the Cutlet orchestrator"""
        logger.info("Cutlet starting...")
        self.running = True

        # Start AppiumService (WinAppDriver)
        logger.info("Starting AppiumService (WinAppDriver)...")
        self.appium_service = AppiumService()
        self.appium_service.start()
        logger.info("AppiumService started successfully")

        # Start components
        await self.excel_pool.start()

        # Send initial heartbeat to register VM BEFORE connecting to watch
        # This ensures vm_store entry exists before watch endpoint check
        logger.info("Cutlet: Sending initial heartbeat to register VM...")
        try:
            await self._send_heartbeat()
            logger.info("Cutlet: Initial heartbeat sent successfully")
        except Exception as e:
            logger.error(f"Cutlet: Failed to send initial heartbeat: {e}")
            # Continue anyway - heartbeat loop will retry

        # Start orchestrator tasks
        tasks = [
            asyncio.create_task(self._watch_sse_events(), name="sse_watcher"),
            asyncio.create_task(self._heartbeat_loop(), name="heartbeat"),
        ]

        try:
            await asyncio.gather(*tasks)
        except Exception as e:
            logger.error(f"Cutlet: Error in main loop: {e}", exc_info=True)
        finally:
            await self.cleanup()

    async def cleanup(self):
        """Cleanup on shutdown"""
        logger.info("Cutlet: Shutting down...")
        self.running = False

        # Stop components
        await self.excel_pool.stop()

        # Stop AppiumService
        if self.appium_service and self.appium_service.is_running:
            logger.info("Stopping AppiumService...")
            self.appium_service.stop()
            logger.info("AppiumService stopped")

        # Close HTTP client
        await self.client.aclose()

        logger.info("Cutlet: Shutdown complete")

    # ============================================================================
    # SSE Event Watcher
    # ============================================================================

    async def _watch_sse_events(self):
        """
        Watch for events from API server via SSE
        This is the main input channel for external events
        """
        logger.info("Cutlet: Starting SSE event watcher...")

        while self.running:
            try:
                await self._connect_sse_stream()
            except httpx.ConnectError as e:
                # Connection errors are expected when API server is down
                logger.warning(f"Cutlet: Cannot connect to API server: {e}")
                # Reconnect after error with jitter
                jitter = random.uniform(1, 4)
                await asyncio.sleep(2 + jitter)
            except httpx.HTTPStatusError as e:
                # HTTP errors (like 404 if VM not registered yet)
                if e.response.status_code == 404:
                    logger.warning(
                        "Cutlet: VM not registered yet (404) - waiting for heartbeat registration..."
                    )
                else:
                    logger.error(
                        f"Cutlet: HTTP error in SSE stream: {e.response.status_code} - {e}"
                    )
                # Reconnect after error with jitter
                jitter = random.uniform(1, 4)
                await asyncio.sleep(2 + jitter)
            except Exception as e:
                # Unexpected errors get full traceback
                logger.error(
                    f"Cutlet: Unexpected error in SSE stream: {e}", exc_info=True
                )
                # Reconnect after error with jitter
                jitter = random.uniform(1, 4)
                await asyncio.sleep(2 + jitter)

    async def _connect_sse_stream(self):
        """Connect to SSE endpoint and receive events"""
        watch_url = f"{self.config.api_server_url}/internal/v1/nodes/{self.vm_id}/watch"
        logger.info(f"Cutlet: Connecting to SSE stream at {watch_url}...")

        async with self.client.stream(
            "GET",
            watch_url,
            timeout=None,
        ) as response:
            logger.info(f"Cutlet: Received response status: {response.status_code}")
            response.raise_for_status()
            logger.info(
                "Cutlet: Connected to SSE stream successfully, starting to read lines..."
            )

            line_count = 0
            async for line in response.aiter_lines():
                line_count += 1
                logger.info(
                    f"Cutlet: Received line {line_count}: {line[:100] if line else '(empty)'}"
                )

                if not self.running:
                    logger.info("Cutlet: Stopping SSE stream (running=False)")
                    break

                # SSE format: "data: {...}\n\n"
                if line.startswith("data: "):
                    event_json = line[6:]  # Remove "data: " prefix
                    try:
                        event_data = json.loads(event_json)
                        logger.info(
                            f"Cutlet: Received SSE event type: {event_data.get('type')}"
                        )
                        await self._handle_external_event(event_data)
                    except Exception as e:
                        logger.error(f"Cutlet: Failed to parse SSE event: {e}")

            logger.warning(
                f"Cutlet: SSE stream ended after {line_count} lines (connection closed)"
            )

    async def _handle_external_event(self, event_data: dict):
        """
        Handle external event from SSE
        Distribute to appropriate component

        Args:
            event_data: Raw event data from SSE
        """
        event_type_str = event_data.get("type")
        if not event_type_str:
            logger.warning(f"Cutlet: Event missing type: {event_data}")
            return

        logger.info(f"Cutlet: Received external event: {event_type_str}")

        try:
            event_type = EventType(event_type_str)

            match event_type:
                case EventType.START_SESSION:
                    await self._handle_start_session(event_data)

                case EventType.STOP_SESSION:
                    await self._handle_stop_session(event_data)

                case EventType.UPDATE:
                    await self._handle_update(event_data)

                case EventType.CONFIGURE_POOL:
                    await self._handle_configure_pool(event_data)

                case EventType.HEALTH_CHECK:
                    # Trigger immediate heartbeat
                    await self._send_heartbeat()

                case _:
                    logger.warning(f"Cutlet: Unknown event type: {event_type}")

        except ValueError:
            logger.error(f"Cutlet: Invalid event type: {event_type_str}")
        except Exception as e:
            logger.error(f"Cutlet: Error handling event: {e}", exc_info=True)

    async def _handle_start_session(self, event_data: dict):
        """
        Handle START_SESSION event
        Extract session info and send to ExcelPool
        """
        session_data = event_data.get("session", {})
        session_id = session_data.get("session_id")
        if not session_id:
            logger.error("Cutlet: START_SESSION missing session_id")
            return

        # Extract session configuration
        init_file_url = session_data.get("init_file_url")
        api_url = session_data.get("api_url")  # Per-session API URL
        agent_url = session_data.get("agent_url")  # Per-session Agent URL
        # Note: timeout, api_url, agent_url not currently passed to allocate_actor
        # They may be used in future for per-session configuration

        if not api_url or not agent_url:
            logger.error(
                f"Cutlet: START_SESSION missing required fields for {session_id}, api_url={api_url}, agent_url={agent_url}"
            )
            return

        logger.info(f"Cutlet: Starting session {session_id}")

        # Call ExcelPool directly (not via event queue)
        session_config = SessionConfig(
            session_id=session_id,
            init_file_url=init_file_url,
            api_url=api_url,
            agent_url=agent_url,
        )
        actor = await self.excel_pool.allocate_actor(session_config=session_config)

        if actor:
            logger.info(
                f"Cutlet: Session {session_id} allocated to actor {actor.actor_id}"
            )
            # Session status will be reported in VM heartbeat
        else:
            logger.error(f"Cutlet: Failed to allocate actor for session {session_id}")
            # Actor failure will be reported in VM heartbeat

    async def _handle_stop_session(self, event_data: dict):
        """Handle STOP_SESSION event"""
        session_data = event_data.get("session", {})
        session_id = session_data.get("session_id")
        if not session_id:
            logger.error("Cutlet: STOP_SESSION missing session_id")
            return

        logger.info(f"Cutlet: Stopping session {session_id}")

        # Call ExcelPool directly (not via event queue)
        success = await self.excel_pool.release_actor(session_id)

        if success:
            logger.info(f"Cutlet: Session {session_id} stopped successfully")
        else:
            logger.error(f"Cutlet: Failed to stop session {session_id}")

    async def _handle_update(self, event_data: dict):
        """Handle UPDATE event"""
        update_info = event_data.get("update", {})
        force = update_info.get("force", False)
        policy = update_info.get("policy", "GRACEFUL")

        logger.info(f"Cutlet: Update requested (force={force}, policy={policy})")

        # Call Updator directly
        result = await self.updator.handle_update(force=force, policy=policy)

        if result["success"] and result["should_restart"]:
            logger.info("Cutlet: Update complete, initiating restart")
            self.should_restart = True
            self.running = False
        elif result["success"]:
            logger.info("Cutlet: Update complete, restart scheduled for later")
        else:
            logger.error("Cutlet: Update failed")

    async def _handle_configure_pool(self, event_data: dict):
        """Handle CONFIGURE_POOL event to update pool size"""
        pool_config = event_data.get("pool", {})
        max_pool_size = pool_config.get("max_pool_size")

        if max_pool_size is None:
            logger.warning("Cutlet: CONFIGURE_POOL missing max_pool_size")
            return

        logger.info(f"Cutlet: Configuring pool max_size={max_pool_size}")

        # Update ExcelPool configuration directly
        self.excel_pool.config.max_pool_size = max_pool_size
        logger.info(f"Cutlet: Pool max_size updated to {max_pool_size}")

    # ============================================================================
    # Heartbeat
    # ============================================================================

    async def _heartbeat_loop(self):
        """Send periodic heartbeats to API server"""
        logger.info(f"Cutlet: Starting heartbeat loop (every {HEARTBEAT_INTERVAL}s)")

        while self.running:
            try:
                await self._send_heartbeat()
            except Exception as e:
                logger.error(f"Cutlet: Error sending heartbeat: {e}")

            await asyncio.sleep(HEARTBEAT_INTERVAL)

    async def _send_heartbeat(self):
        """Send lightweight heartbeat with VM metadata and capacity stats"""
        try:
            # Get pool stats and remove heavy actor details
            pool_stats = self.excel_pool.get_stats()
            # Remove actors dict (heavy, not needed for liveness)
            pool_stats.pop("actors", None)

            # Build lightweight payload
            # Note: Individual actor status is reported via session heartbeats
            payload = {
                "vm_id": self.vm_id,
                "version": __version__,
                **self.vm_metadata,  # instance_type, region, availability_zone, provider
                **pool_stats,  # capacity, pool_config, active_sessions
            }

            logger.debug(
                f"Cutlet: Sending heartbeat with payload keys: {list(payload.keys())}"
            )

            response = await self.client.put(
                f"{self.config.api_server_url}/internal/v1/nodes/{self.vm_id}/lease",
                json=payload,
            )
            response.raise_for_status()

            # Process response signals
            response_data = response.json()
            await self._process_heartbeat_response(response_data)

            logger.debug("Cutlet: Heartbeat sent successfully")

        except httpx.ConnectError:
            # Connection errors are expected when API server is down
            logger.warning(
                f"Cutlet: Cannot send heartbeat, API server {self.config.api_server_url} unreachable"
            )
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                logger.warning(
                    f"Cutlet: VM {self.vm_id} not found in API server {self.config.api_server_url}"
                )
            else:
                logger.error(f"Cutlet: Failed to send heartbeat: {e}")
        except Exception as e:
            logger.error(f"Cutlet: Error sending heartbeat: {e}")

    async def _process_heartbeat_response(self, data: dict):
        """Process signals from heartbeat response"""
        # Check for signals in heartbeat response
        should_update = data.get("should_update", False)
        should_reboot = data.get("should_reboot", False)

        if should_reboot:
            logger.warning("Cutlet: Reboot signal received")
            self.should_restart = True
            self.running = False

        elif should_update:
            logger.info("Cutlet: Update signal received")
            force = data.get("force_update", False)
            policy = data.get("restart_policy", "GRACEFUL")

            # Call Updator directly
            result = await self.updator.handle_update(force=force, policy=policy)

            if result["success"] and result["should_restart"]:
                logger.info("Cutlet: Update complete, initiating restart")
                self.should_restart = True
                self.running = False
