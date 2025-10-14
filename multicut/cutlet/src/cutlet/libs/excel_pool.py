"""
ExcelPool - Resource manager for Excel instances

Manages a pool of ExcelActor instances:
- Maintains pool of actors (idle/busy/failed)
- Allocates actors to new sessions
- Tracks capacity and reports to VMMonitor
- Handles actor failures and restarts
"""

import asyncio
import logging
import threading
from typing import Optional

import httpx
import xlwings as xw

from cutlet.libs.config import (
    ExcelActorConfig,
    ExcelPoolConfig,
    PoolCapacity,
    SessionConfig,
)
from cutlet.libs.events import ActorState
from cutlet.libs.excel_actor import ExcelActor
from cutlet.libs.excel_session import ExcelSession

logger = logging.getLogger(__name__)


class ExcelPool:
    """
    Manages pool of ExcelActor instances for handling sessions
    """

    def __init__(self, config: ExcelPoolConfig):
        self.config = config

        # Actor pools
        self.actors: dict[str, ExcelActor] = {}  # actor_id -> ExcelActor

        # Session management
        self.sessions: dict[str, ExcelSession] = {}  # session_id -> ExcelSession
        self.session_to_actor: dict[str, str] = {}  # session_id -> actor_id

        # Shared HTTP client for all actors and sessions
        self._http_client: Optional[httpx.AsyncClient] = None

        # State tracking
        self.running = False
        self.next_actor_id = 0

        # Session lock ensures only one session start/stop at a time
        # Prevents race conditions with window focus and UI automation
        self._session_lock = threading.Lock()

        logger.info(
            f"ExcelPool initialized (max_size={config.max_pool_size}, min_size={config.min_pool_size})"
        )

    async def start(self):
        """Start the pool and initialize minimum actors"""
        logger.info("ExcelPool starting...")
        self.running = True

        # Create shared HTTP client for all actors (initialized once, reused)
        self._http_client = httpx.AsyncClient(
            timeout=60.0,
            limits=httpx.Limits(
                max_keepalive_connections=10,
                max_connections=20,
            ),
        )
        logger.info("ExcelPool: Created shared HTTP client")

        # Kill any existing Excel processes for fresh start
        await self._kill_existing_excel_processes()

        # Pre-warm minimum actors
        for _ in range(self.config.min_pool_size):
            await self._create_actor()

        # Start monitoring task
        self.monitor_task = asyncio.create_task(
            self._monitor_actors(), name="pool_monitor"
        )

        logger.info(f"ExcelPool started with {len(self.actors)} actors")

    async def stop(self):
        """Stop all actors and cleanup"""
        logger.info("ExcelPool stopping...")
        self.running = False

        # Cleanup all actors
        cleanup_tasks = [actor.cleanup() for actor in self.actors.values()]
        await asyncio.gather(*cleanup_tasks, return_exceptions=True)

        self.actors.clear()
        self.session_to_actor.clear()

        if self.monitor_task:
            self.monitor_task.cancel()

        # Close shared HTTP client
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None
            logger.info("ExcelPool: Closed shared HTTP client")

        logger.info("ExcelPool stopped")

    async def allocate_actor(
        self, session_config: SessionConfig
    ) -> Optional[ExcelActor]:
        """
        Allocate an actor for a new session

        Creates an ExcelSession object and assigns it to an available actor

        Args:
            session_config: Session configuration

        Returns:
            ExcelActor if allocated, None if pool is full
        """
        session_id = session_config.session_id
        logger.info(f"ExcelPool: Allocating actor for session {session_id}")

        # Create ExcelSession
        session = ExcelSession(
            config=session_config,
            http_client=self._http_client,
            api_server_url=self.config.api_server_url,
        )
        self.sessions[session_id] = session
        session.start_heartbeat()

        # Find idle actor or create new one
        actor = self._find_idle_actor()

        if not actor:
            # Try to create new actor if under max pool size
            if len(self.actors) < self.config.max_pool_size:
                actor = await self._create_actor()
            else:
                logger.warning(
                    f"ExcelPool: No actors available, pool at max capacity ({self.config.max_pool_size})"
                )
                # Clean up session
                del self.sessions[session_id]
                return None

        if not actor:
            # Clean up session
            del self.sessions[session_id]
            return None

        # Assign session to actor
        session.assign_to_actor(actor.actor_id)
        self.session_to_actor[session_id] = actor.actor_id

        # Start session on actor
        # Acquire session lock to prevent concurrent session operations
        with self._session_lock:
            logger.info(
                f"ExcelPool: Allocating actor for session {session_id} (lock acquired)"
            )
            success = await actor.start_session(session)

        if not success:
            logger.error(
                f"ExcelPool: Failed to start session {session_id} on actor {actor.actor_id}"
            )
            # Mark actor as failed
            actor.state = ActorState.FAILED
            # Clean up session
            del self.sessions[session_id]
            del self.session_to_actor[session_id]
            return None

        logger.info(
            f"ExcelPool: Allocated actor {actor.actor_id} for session {session_id}"
        )
        return actor

    async def release_actor(self, session_id: str) -> bool:
        """
        Release actor from session, return to idle state

        Protected by _session_lock to ensure only one session stops at a time.

        Args:
            session_id: Session identifier

        Returns:
            True if released successfully
        """
        actor_id = self.session_to_actor.get(session_id)
        if not actor_id:
            logger.warning(f"ExcelPool: No actor found for session {session_id}")
            return False

        actor = self.actors.get(actor_id)
        if not actor:
            logger.warning(f"ExcelPool: Actor {actor_id} not found in pool")
            return False

        logger.info(f"ExcelPool: Releasing actor {actor_id} from session {session_id}")

        # Get session object
        session = self.sessions.get(session_id)

        # Stop session heartbeat
        if session:
            session.set_state("stopped")
            await session.stop_heartbeat()

        # Acquire session lock to prevent concurrent session operations
        with self._session_lock:
            # Stop session on actor
            success = await actor.stop_session()

        # Clean up session and mapping
        if session_id in self.sessions:
            del self.sessions[session_id]
        if session_id in self.session_to_actor:
            del self.session_to_actor[session_id]

        if not success:
            logger.warning(
                f"ExcelPool: Failed to stop session on actor {actor_id}, marking as failed"
            )
            actor.state = ActorState.FAILED
            return False

        logger.info(f"ExcelPool: Actor {actor_id} released and ready")
        return True

    async def _kill_existing_excel_processes(self):
        """
        Kill any existing Excel processes for a fresh start
        """
        logger.info("ExcelPool: Killing any existing Excel processes...")

        def _kill_all_excel():
            """Kill all Excel apps (runs in executor)"""
            # Get all running Excel apps
            apps_to_kill = list(xw.apps)

            for app in apps_to_kill:
                try:
                    app.kill()
                    logger.debug(f"ExcelPool: Killed Excel app {app.pid}")
                except Exception as e:
                    logger.debug(f"ExcelPool: Error killing Excel app: {e}")

            return len(apps_to_kill)

        try:
            loop = asyncio.get_event_loop()
            count = await loop.run_in_executor(None, _kill_all_excel)

            if count > 0:
                logger.info(f"ExcelPool: Killed {count} existing Excel process(es)")
            else:
                logger.info("ExcelPool: No existing Excel processes found")
        except Exception as e:
            logger.warning(f"ExcelPool: Could not kill existing Excel processes: {e}")

    def _find_idle_actor(self) -> Optional[ExcelActor]:
        """Find an idle actor in the pool"""
        for actor in self.actors.values():
            if actor.is_available():
                return actor
        return None

    async def _create_actor(self) -> Optional[ExcelActor]:
        """
        Create and initialize a new actor

        Returns:
            Initialized ExcelActor or None if creation failed
        """
        actor_id = f"actor_{self.next_actor_id}"
        self.next_actor_id += 1

        logger.info(f"ExcelPool: Creating new actor {actor_id}")

        # Create actor config with shared HTTP client
        actor_config = ExcelActorConfig(
            actor_id=actor_id,
            work_dir=self.config.work_dir,
            http_client=self._http_client,
            api_server_url=self.config.api_server_url,
            visible=True,
        )

        # Create and initialize actor
        actor = ExcelActor(actor_config)
        success = await actor.initialize()

        if not success:
            logger.error(f"ExcelPool: Failed to initialize actor {actor_id}")
            return None

        # Add to pool
        self.actors[actor_id] = actor

        logger.info(f"ExcelPool: Actor {actor_id} created and ready")
        return actor

    async def _monitor_actors(self):
        """
        Monitor actor health and restart failed actors
        Runs continuously while pool is running
        """
        logger.info("ExcelPool: Starting actor monitor")

        while self.running:
            try:
                # Check each actor health
                for actor_id, actor in list(self.actors.items()):
                    if not actor.is_healthy():
                        logger.warning(f"ExcelPool: Actor {actor_id} is unhealthy")
                        await self._handle_failed_actor(actor_id)

                # Ensure minimum pool size
                idle_count = sum(1 for a in self.actors.values() if a.is_available())
                if idle_count < self.config.min_pool_size:
                    needed = self.config.min_pool_size - idle_count
                    logger.info(
                        f"ExcelPool: Need {needed} more idle actors to meet min_pool_size"
                    )
                    # Calculate how many we can actually create
                    max_to_create = min(
                        needed, self.config.max_pool_size - len(self.actors)
                    )

                    # Create actors concurrently
                    if max_to_create > 0:
                        tasks = [self._create_actor() for _ in range(max_to_create)]
                        await asyncio.gather(*tasks, return_exceptions=True)

                # NOTE: It is NOT local actor's responsibility to check for sessions exceeding timeout
                # so, the release actor is not called here.
                # TODO: we may want to reduce some idle actors, but we need to monitor idle time later.

            except Exception as e:
                logger.error(f"ExcelPool: Error in monitor loop: {e}", exc_info=True)

            # Monitor interval
            await asyncio.sleep(self.config.heartbeat_interval)

        logger.info("ExcelPool: Actor monitor stopped")

    async def _handle_failed_actor(self, actor_id: str):
        """
        Handle a failed actor: cleanup and remove from pool

        Args:
            actor_id: ID of failed actor
        """
        logger.info(f"ExcelPool: Handling failed actor {actor_id}")

        actor = self.actors.get(actor_id)
        if not actor:
            return

        # Cleanup actor
        try:
            await actor.cleanup()
        except Exception as e:
            logger.error(f"ExcelPool: Error cleaning up failed actor {actor_id}: {e}")

        # Remove from pool
        del self.actors[actor_id]

        # Remove any session mappings
        sessions_to_remove = [
            sid for sid, aid in self.session_to_actor.items() if aid == actor_id
        ]
        for session_id in sessions_to_remove:
            del self.session_to_actor[session_id]

        logger.info(f"ExcelPool: Failed actor {actor_id} removed from pool")

    def get_capacity(self) -> PoolCapacity:
        """
        Get current pool capacity

        Returns:
            PoolCapacity with current state
        """
        total = len(self.actors)
        idle = sum(1 for a in self.actors.values() if a.state == ActorState.READY)
        busy = sum(1 for a in self.actors.values() if a.state == ActorState.BUSY)
        failed = sum(1 for a in self.actors.values() if a.state == ActorState.FAILED)

        return PoolCapacity(total=total, idle=idle, busy=busy, failed=failed)

    def get_stats(self) -> dict:
        """Get detailed pool statistics"""
        capacity = self.get_capacity()
        return {
            "capacity": {
                "total": capacity.total,
                "idle": capacity.idle,
                "busy": capacity.busy,
                "failed": capacity.failed,
                "available": capacity.available,
            },
            "pool_config": {
                "max_pool_size": self.config.max_pool_size,
                "min_pool_size": self.config.min_pool_size,
            },
            "active_sessions": len(self.session_to_actor),
        }
