"""
CLI tool for setting up Microsoft authentication.

Run this once to manually log in and save your auth state for reuse.

Usage:
    uv run -m shortcut_webenv.webenv.cli.excel.setup_addin_auth
"""

import asyncio
import logging

from playwright.async_api import async_playwright

from webenv.server.excel.auth_utils import save_auth_state
from webenv.server.excel.constants import AUTH_DIR, EXCEL_ONLINE_URL

logging.basicConfig(level=logging.INFO)


async def setup_auth():
    """
    Interactive auth setup: opens browser for manual login, then saves auth state.

    Run this once to capture your Microsoft login session.
    """
    # Create auth directory
    AUTH_DIR.mkdir(parents=True, exist_ok=True)

    # Start Playwright
    playwright_instance = await async_playwright().start()

    browser = await playwright_instance.chromium.launch(
        headless=False,  # Must be visible for manual login
        args=[
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-blink-features=AutomationControlled",
        ],
    )
    logging.info("Browser launched for auth setup")

    context = await browser.new_context(
        viewport={
            "width": 1920,
            "height": 1080,
        },  # use max viewport so nothing is hidden
        user_agent=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
    )

    page = await context.new_page()

    # Navigate to Excel Online
    logging.info(f"Navigating to {EXCEL_ONLINE_URL}")
    logging.info("Please log in manually. Press Enter in the terminal when done...")

    await page.goto(EXCEL_ONLINE_URL, timeout=120000, wait_until="domcontentloaded")

    # Wait for user to complete login
    input("\n>>> Press Enter after you've logged in and see Excel Online... ")

    # Save auth state
    await save_auth_state(context, page)

    # Take a screenshot to confirm logged-in state
    screenshot_path = AUTH_DIR / "logged_in_screenshot.png"
    await page.screenshot(path=str(screenshot_path))
    logging.info(f"Screenshot saved to {screenshot_path}")

    # Cleanup
    await context.close()
    await browser.close()
    await playwright_instance.stop()

    logging.info("\n" + "=" * 50)
    logging.info("Auth setup complete!")
    logging.info(f"Auth files saved to: {AUTH_DIR}")
    logging.info("=" * 50)
    logging.info("\nYou can now start the server with:")
    logging.info("  uvicorn webenv.server.excel_env_app:app --reload")
    logging.info(
        "\nNOTE: .auth/ is in .gitignore - these files contain sensitive session data!"
    )


def main():
    """Entry point for CLI."""
    asyncio.run(setup_auth())


if __name__ == "__main__":
    main()
