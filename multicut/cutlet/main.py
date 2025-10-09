"""
Cutlet - VM Node Agent (like kubelet)

Main entry point that starts the Cutlet.

Architecture:
- Cutlet: Monitors VM health and watches for session assignments
- CutletSession: Manages individual session lifecycle and heartbeats

The Cutlet spawns CutletSession instances when new sessions are assigned.
Each CutletSession independently manages its session's heartbeat and lifecycle.
"""

import asyncio
import logging
import os
import platform
import socket
import sys

from multicut.cutlet.cutlet import Cutlet

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def get_hostname() -> str:
    """
    Get hostname that works on both Windows and Unix-like systems.

    Priority:
    1. socket.gethostname() (cross-platform)
    2. platform.node() (fallback)
    """

    # Try socket.gethostname() (works on all platforms)
    try:
        hostname = socket.gethostname()
        if hostname:
            return hostname
    except Exception:
        pass

    # Fallback to platform.node()
    try:
        hostname = platform.node()
        if hostname:
            return hostname
    except Exception:
        pass

    # Last resort
    return "unknown-hostname"


async def main():
    """Main entry point"""
    # Configuration from environment variables
    api_server_url = os.getenv("API_SERVER_URL", "http://localhost:8000")

    # Get VM ID (prefer explicit VM_ID, fallback to hostname-based ID)
    vm_id = os.getenv("VM_ID", f"vm-{get_hostname()}")

    logger.info("=" * 60)
    logger.info("Cutlet - VM Node Agent")
    logger.info("=" * 60)
    logger.info(f"VM ID: {vm_id}")
    logger.info(f"API Server: {api_server_url}")
    logger.info("=" * 60)
    logger.info("")
    logger.info("Architecture:")
    logger.info("- Cutlet: Monitors VM health and watches for sessions")
    logger.info("- CutletSession: Manages individual session lifecycle")
    logger.info("")

    # Create and start cutlet
    cutlet = Cutlet(
        api_server_url=api_server_url,
        vm_id=vm_id,
    )

    try:
        await cutlet.start()
    except KeyboardInterrupt:
        logger.info("Received shutdown signal")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        await cutlet.cleanup()
        sys.exit(1)
    finally:
        await cutlet.cleanup()
        sys.exit(0)


if __name__ == "__main__":
    asyncio.run(main())
