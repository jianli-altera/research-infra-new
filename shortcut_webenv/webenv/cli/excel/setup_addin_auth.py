"""
CLI tool demonstrating the Excel Online add-in authentication flow.

This script demonstrates the two-phase auth setup:

Phase 1 - Create base auth state (run once):
    1. Login to Microsoft
    2. Upload manifest
    3. Open add-in
    4. Authenticate add-in
    5. Save entire state (this is the base state that all Excel cloud benchmarks use)

Phase 2 - Load with custom URL (for development/testing):
    1. Load the base state
    2. Modify the add-in manifest XML to include a custom source URL
    3. Open a new file & authenticate add-in

Usage:
    # Phase 1: Create base auth state
    uv run -m shortcut_webenv.webenv.cli.excel.setup_addin_auth

    # Phase 2: Load with custom add-in source URL
    uv run -m shortcut_webenv.webenv.cli.excel.setup_addin_auth \
        --custom-url https://localhost:4000
"""

import argparse
import asyncio
import logging

from playwright.async_api import async_playwright

from webenv.server.excel.auth_utils import (
    load_base_state_with_custom_url,
    setup_base_auth_state,
)
from webenv.server.excel.constants import (
    AUTH_DIR,
    DEFAULT_ADDIN_SOURCE_URL,
)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


async def run_base_auth_setup(source_url: str) -> None:
    """
    Run the base auth setup flow (Phase 1).

    Creates the base auth state by logging into Microsoft, loading the add-in,
    and saving the complete authenticated state.
    """
    logger.info("=" * 60)
    logger.info("PHASE 1: CREATE BASE AUTH STATE")
    logger.info("=" * 60)
    logger.info(f"Add-in source URL: {source_url}")

    playwright_instance = await async_playwright().start()
    browser = await playwright_instance.chromium.launch(
        headless=False,
        args=[
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-blink-features=AutomationControlled",
        ],
    )

    try:
        await setup_base_auth_state(browser, source_url)

        logger.info("=" * 60)
        logger.info("BASE AUTH STATE CREATED SUCCESSFULLY")
        logger.info("=" * 60)
        logger.info(f"Auth files saved to: {AUTH_DIR}")
        logger.info("\nYou can now use the auth state with:")
        logger.info("  load_storage_state_with_addin(source_url)")
        logger.info(
            "\nNOTE: .auth/ is in .gitignore - these files contain sensitive session data!"
        )

        input("\n>>> Press Enter to close browser... ")

    except KeyboardInterrupt:
        logger.info("\nInterrupted by user.")
    except Exception as e:
        logger.error(f"Error during auth setup: {e}")
        raise
    finally:
        await browser.close()
        await playwright_instance.stop()


async def run_custom_url_flow(custom_url: str) -> None:
    """
    Run the custom URL flow (Phase 2).

    Loads the saved base auth state with a custom add-in source URL.
    Useful for testing local development servers.
    """
    logger.info("=" * 60)
    logger.info("PHASE 2: LOAD WITH CUSTOM URL")
    logger.info("=" * 60)
    logger.info(f"Custom add-in source URL: {custom_url}")

    playwright_instance = await async_playwright().start()
    browser = await playwright_instance.chromium.launch(
        headless=False,
        args=[
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-blink-features=AutomationControlled",
        ],
    )

    context = None
    try:
        context, page = await load_base_state_with_custom_url(browser, custom_url)

        logger.info("=" * 60)
        logger.info("ADD-IN LOADED WITH CUSTOM URL")
        logger.info("=" * 60)
        logger.info(f"Add-in is now running from: {custom_url}")
        logger.info("The browser will stay open for testing.")

        input("\n>>> Press Enter to close browser... ")

    except KeyboardInterrupt:
        logger.info("\nInterrupted by user.")
    except Exception as e:
        logger.error(f"Error loading custom URL: {e}")
        raise
    finally:
        if context:
            await context.close()
        await browser.close()
        await playwright_instance.stop()


def main():
    """Entry point for CLI."""
    parser = argparse.ArgumentParser(
        description="Set up Microsoft and add-in authentication for Excel Online benchmarking"
    )
    parser.add_argument(
        "--source-url",
        default=DEFAULT_ADDIN_SOURCE_URL,
        help=f"Add-in source URL for base auth state (default: {DEFAULT_ADDIN_SOURCE_URL})",
    )
    parser.add_argument(
        "--custom-url",
        default=None,
        help="Custom add-in source URL to load with existing base state (Phase 2)",
    )

    args = parser.parse_args()

    if args.custom_url:
        # Phase 2: Load with custom URL
        asyncio.run(run_custom_url_flow(args.custom_url))
    else:
        # Phase 1: Create base auth state
        asyncio.run(run_base_auth_setup(args.source_url))


if __name__ == "__main__":
    main()
