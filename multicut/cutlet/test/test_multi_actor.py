"""
Test script to simulate ExcelPool with multiple actors

This test:
1. Starts AppiumService (WinAppDriver)
2. Creates 2 Excel Actors (simulating a pool)
3. Runs sessions alternately between actors to test focus management
4. Times each session start/stop
5. Cleans up

Usage:
    cd multicut/cutlet
    uv run python test/test_multi_actor.py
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
    """Run multiple Excel Actors to test focus management"""

    # 1. Start AppiumService (WinAppDriver)
    logger.info("Starting AppiumService (WinAppDriver)...")
    appium_service = AppiumService()
    appium_service.start()
    logger.info("AppiumService started successfully")

    # Create shared HTTP client
    http_client = httpx.AsyncClient(
        timeout=60.0,
        limits=httpx.Limits(
            max_keepalive_connections=10,
            max_connections=20,
        ),
    )
    logger.info("HTTP client created")

    try:
        work_dir = Path.cwd() / "test_workdir"
        work_dir.mkdir(parents=True, exist_ok=True)

        # 2. Create 2 ExcelActors (simulating pool)
        logger.info("=" * 80)
        logger.info("Creating 2 Excel Actors...")
        logger.info("=" * 80)

        actors = []
        for i in range(2):
            actor_config = ExcelActorConfig(
                actor_id=f"actor_{i}",
                work_dir=work_dir,
                http_client=http_client,
                visible=True,
                api_server_url="http://localhost:8000",
            )
            actor = ExcelActor(config=actor_config)

            logger.info(f"Initializing actor_{i}...")
            success = await actor.initialize()
            if not success:
                logger.error(f"Failed to initialize actor_{i}")
                return

            actors.append(actor)
            logger.info(f"✓ actor_{i} initialized")

        logger.info(f"\n✓ All {len(actors)} actors ready!\n")

        # 3. Run sessions alternately between actors
        logger.info("=" * 80)
        logger.info("Running sessions alternately between actors")
        logger.info("=" * 80)

        num_rounds = 2  # 2 rounds per actor = 4 total sessions
        session_times = []

        for round_num in range(num_rounds):
            for actor_idx, actor in enumerate(actors):
                session_id = f"session_actor{actor_idx}_round{round_num + 1}"

                logger.info("")
                logger.info("=" * 80)
                logger.info(f"SESSION: {session_id}")
                logger.info(f"Actor: {actor.actor_id}")
                logger.info("=" * 80)

                # Create session configuration
                session_config = SessionConfig(
                    session_id=session_id,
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

                # Start session
                logger.info(f"Starting session on {actor.actor_id}...")
                start_time = time.time()
                success = await actor.start_session(session)
                session_start_time = time.time() - start_time

                if not success:
                    logger.error(f"Failed to start session on {actor.actor_id}")
                    continue

                logger.info(f"✓ Session started in {session_start_time:.2f}s")

                # Simulate work
                logger.info("Simulating work (2s)...")
                await asyncio.sleep(2)

                # Stop session
                logger.info(f"Stopping session on {actor.actor_id}...")
                stop_start_time = time.time()
                session.set_state("stopped")
                await session.stop_heartbeat()
                await actor.stop_session()
                session_stop_time = time.time() - stop_start_time

                logger.info(f"✓ Session stopped in {session_stop_time:.2f}s")

                session_times.append(
                    {
                        "session_id": session_id,
                        "actor": actor.actor_id,
                        "start_time": session_start_time,
                        "stop_time": session_stop_time,
                        "total_time": session_start_time + session_stop_time,
                    }
                )

        # Print timing summary
        logger.info("")
        logger.info("=" * 80)
        logger.info("TIMING SUMMARY")
        logger.info("=" * 80)

        for timing in session_times:
            logger.info(
                f"{timing['session_id']} ({timing['actor']}): "
                f"start={timing['start_time']:.2f}s, stop={timing['stop_time']:.2f}s, "
                f"total={timing['total_time']:.2f}s"
            )

        # Calculate averages
        avg_start = sum(t["start_time"] for t in session_times) / len(session_times)
        avg_stop = sum(t["stop_time"] for t in session_times) / len(session_times)
        avg_total = sum(t["total_time"] for t in session_times) / len(session_times)

        logger.info("-" * 80)
        logger.info(
            f"Average: start={avg_start:.2f}s, stop={avg_stop:.2f}s, total={avg_total:.2f}s"
        )
        logger.info("=" * 80)

        # 4. Cleanup all actors
        logger.info("")
        logger.info("Cleaning up actors...")
        for actor in actors:
            logger.info(f"Cleaning up {actor.actor_id}...")
            await actor.cleanup()
            logger.info(f"✓ {actor.actor_id} cleaned up")

        logger.info("")
        logger.info("✓ Test completed successfully!")

    finally:
        # Close HTTP client
        logger.info("Closing HTTP client...")
        await http_client.aclose()
        logger.info("HTTP client closed")

        # Stop AppiumService
        if appium_service and appium_service.is_running:
            logger.info("Stopping AppiumService...")
            appium_service.stop()
            logger.info("AppiumService stopped")


if __name__ == "__main__":
    asyncio.run(main())
