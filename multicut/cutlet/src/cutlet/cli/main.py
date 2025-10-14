"""
Main entry point for Cutlet binary

Initializes Cutlet orchestrator and starts the event loop
"""

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from cutlet.libs.cloud_metadata import get_vm_id
from cutlet.libs.config import CutletConfig
from cutlet.libs.constants import DEFAULT_API_SERVER_URL, DEFAULT_WORK_DIR
from cutlet.libs.orchestrator import Cutlet
from cutlet.libs.version import __version__
from cutlet.utils import initialize_com_environment

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("cutlet.log"),
    ],
)

logger = logging.getLogger(__name__)


def load_config_from_args() -> CutletConfig:
    """Parse command line arguments and create config"""
    parser = argparse.ArgumentParser(description="Cutlet - Excel automation agent")

    parser.add_argument(
        "--api-server-url",
        help="API server URL",
        default=DEFAULT_API_SERVER_URL,
    )

    # Pool configuration
    parser.add_argument(
        "--max-pool-size",
        type=int,
        default=2,
        help="Maximum pool size (can be updated via events)",
    )

    # Paths
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=Path(DEFAULT_WORK_DIR),
        help="Work directory",
    )
    parser.add_argument(
        "--git-repo-path", type=Path, default=Path.cwd(), help="Git repository path"
    )

    args = parser.parse_args()

    # Get vm_id (auto-detect from cloud or use provided value)
    vm_id = get_vm_id()

    # Create config
    config = CutletConfig(
        vm_id=vm_id,
        api_server_url=args.api_server_url,
        max_pool_size=args.max_pool_size,
        work_dir=args.work_dir,
        git_repo_path=args.git_repo_path,
    )

    return config


async def main():
    """Main entry point"""
    logger.info("=" * 80)
    logger.info(f"Cutlet v{__version__} - Excel Automation Orchestrator")
    logger.info("=" * 80)

    # Initialize COM environment (clear cache, verify Excel COM)
    if not initialize_com_environment():
        logger.error("Failed to initialize COM environment")
        return 1

    # Load configuration
    config = load_config_from_args()
    logger.info(f"Configuration: vm_id={config.vm_id}")
    logger.info(f"  API Server: {config.api_server_url}")
    logger.info(f"  Max Pool Size: {config.max_pool_size}")
    logger.info(f"  Work Dir: {config.work_dir}")

    # Create Cutlet orchestrator
    cutlet = Cutlet(config)

    # Start Cutlet (blocks until shutdown)
    try:
        await cutlet.start()
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        return 1

    # Check if restart is needed
    if cutlet.should_restart:
        logger.info("Restart requested, exiting with code 0")
        return 0
    else:
        logger.info("Clean shutdown, exiting with code 0")
        return 0


def cli():
    """CLI entry point for installed script"""
    sys.exit(asyncio.run(main()))


if __name__ == "__main__":
    cli()
