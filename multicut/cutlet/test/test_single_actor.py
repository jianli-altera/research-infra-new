"""
Simple test file to run a single Excel Actor with AppiumService

This test:
1. Starts AppiumService (WinAppDriver)
2. Creates and initializes one Excel Actor
3. Starts a session with test configuration
4. Waits for user to interact/debug
5. Cleans up

Usage:
    cd multicut/cutlet
    uv run python test/test_single_actor.py
"""

import asyncio
import logging
import time
from pathlib import Path

import httpx
from appium.webdriver.appium_service import AppiumService
from cutlet.libs.config import ExcelActorConfig, SessionConfig
from cutlet.libs.excel_actor import ExcelActor
from cutlet.libs.excel_session import ExcelSession

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def main():
    """Run a single Excel Actor for debugging"""

    # 1. Start AppiumService (WinAppDriver)
    logger.info("Starting AppiumService (WinAppDriver)...")
    appium_service = AppiumService()
    appium_service.start()
    logger.info("AppiumService started successfully")

    # Create HTTP client for actor
    http_client = httpx.AsyncClient(
        timeout=60.0,
        limits=httpx.Limits(
            max_keepalive_connections=5,
            max_connections=10,
        ),
    )
    logger.info("HTTP client created")

    try:
        # 2. Create ExcelActor configuration
        work_dir = Path.cwd() / "test_workdir"
        work_dir.mkdir(parents=True, exist_ok=True)

        actor_config = ExcelActorConfig(
            actor_id="test_actor_1",
            work_dir=work_dir,
            http_client=http_client,
            visible=True,  # Make Excel visible for debugging
            api_server_url="http://localhost:8000",
        )

        logger.info("Creating Excel Actor...")
        actor = ExcelActor(config=actor_config)

        # 3. Initialize the actor (start Excel)
        logger.info("Initializing Excel Actor (starting Excel)...")
        success = await actor.initialize()
        if not success:
            logger.error("Failed to initialize actor")
            return

        logger.info("Excel Actor initialized successfully")

        # 4. Run multiple sessions to benchmark driver initialization overhead
        num_sessions = 3
        session_times = []

        for i in range(num_sessions):
            logger.info("=" * 80)
            logger.info(f"SESSION {i + 1}/{num_sessions}")
            logger.info("=" * 80)

            # Create session configuration
            session_config = SessionConfig(
                session_id=f"test_session_{i + 1}",
                init_file_url="https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx",
                api_url="https://pr-403.shortcut.ai",
                agent_url="https://longcut-xkfx.onrender.com/",
            )

            # Create ExcelSession and start heartbeat
            session = ExcelSession(
                config=session_config,
                http_client=http_client,
                api_server_url="http://localhost:8000",
            )
            session.assign_to_actor(actor.actor_id)
            session.start_heartbeat()

            # Start the session with timing
            logger.info(f"Starting session {i + 1}...")
            start_time = time.time()
            success = await actor.start_session(session)
            session_start_time = time.time() - start_time

            if not success:
                logger.error(f"Failed to start session {i + 1}")
                continue

            logger.info(f"✓ Session {i + 1} started in {session_start_time:.2f}s")

            # Wait a bit to simulate work
            await asyncio.sleep(2)

            # Stop the session with timing
            logger.info(f"Stopping session {i + 1}...")
            stop_start_time = time.time()
            session.set_state("stopped")
            await session.stop_heartbeat()
            await actor.stop_session()
            session_stop_time = time.time() - stop_start_time

            logger.info(f"✓ Session {i + 1} stopped in {session_stop_time:.2f}s")

            session_times.append(
                {
                    "session": i + 1,
                    "start_time": session_start_time,
                    "stop_time": session_stop_time,
                    "total_time": session_start_time + session_stop_time,
                }
            )

            logger.info("")

        # Print timing summary
        logger.info("=" * 80)
        logger.info("TIMING SUMMARY")
        logger.info("=" * 80)
        for timing in session_times:
            logger.info(
                f"Session {timing['session']}: start={timing['start_time']:.2f}s, stop={timing['stop_time']:.2f}s, total={timing['total_time']:.2f}s"
            )

        avg_start = sum(t["start_time"] for t in session_times) / len(session_times)
        avg_stop = sum(t["stop_time"] for t in session_times) / len(session_times)
        avg_total = sum(t["total_time"] for t in session_times) / len(session_times)

        logger.info("-" * 80)
        logger.info(
            f"Average: start={avg_start:.2f}s, stop={avg_stop:.2f}s, total={avg_total:.2f}s"
        )
        logger.info("=" * 80)
        logger.info("")
        logger.info("Note: Driver initialization happens during 'start' (~2s overhead)")
        logger.info("Note: Driver quit happens during 'stop' (~0.1s overhead)")
        logger.info("=" * 80)

        # 8. Cleanup actor
        logger.info("Cleaning up actor...")
        await actor.cleanup()

        logger.info("Test completed successfully!")

    finally:
        # 9. Close HTTP client
        logger.info("Closing HTTP client...")
        await http_client.aclose()
        logger.info("HTTP client closed")

        # 10. Stop AppiumService
        if appium_service and appium_service.is_running:
            logger.info("Stopping AppiumService...")
            appium_service.stop()
            logger.info("AppiumService stopped")


if __name__ == "__main__":
    asyncio.run(main())
