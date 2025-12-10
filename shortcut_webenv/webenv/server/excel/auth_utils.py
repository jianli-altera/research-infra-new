"""
Authentication utilities for Microsoft/Excel Online sessions.

Handles saving and restoring browser auth state including:
- Cookies and localStorage (via Playwright's storageState)
- sessionStorage (requires manual handling)
"""

import json
import logging
from pathlib import Path

from playwright.async_api import BrowserContext, Page

from webenv.server.excel.constants import (
    AUTH_DIR,
    AUTH_STATE_FILE,
    SESSION_STORAGE_FILE,
)

logging.basicConfig(level=logging.INFO)


def ensure_auth_dir():
    """Create auth directory if it doesn't exist."""
    AUTH_DIR.mkdir(parents=True, exist_ok=True)


def auth_state_exists() -> bool:
    """Check if saved auth state exists."""
    return AUTH_STATE_FILE.exists()


async def save_auth_state(context: BrowserContext, page: Page):
    """
    Save complete auth state (cookies, localStorage, sessionStorage).

    Call this after manual login to persist the session.
    """
    ensure_auth_dir()

    # Save cookies and localStorage via Playwright
    await context.storage_state(path=str(AUTH_STATE_FILE))
    logging.info(f"Auth state saved to {AUTH_STATE_FILE}")

    # Save sessionStorage separately (not included in storage_state)
    await save_session_storage(page, SESSION_STORAGE_FILE)


async def save_session_storage(page: Page, filepath: Path):
    """Save sessionStorage to a file (not automatically persisted by Playwright)."""
    session_storage = await page.evaluate("() => JSON.stringify(sessionStorage)")
    filepath.write_text(session_storage, encoding="utf-8")
    logging.info(f"Session storage saved to {filepath}")


async def restore_session_storage(context: BrowserContext, filepath: Path = None):
    """
    Restore sessionStorage from a file before page loads.

    Uses add_init_script to inject sessionStorage before any page navigation.
    """
    filepath = filepath or SESSION_STORAGE_FILE

    if not filepath.exists():
        logging.warning(f"Session storage file not found: {filepath}")
        return

    session_data = json.loads(filepath.read_text(encoding="utf-8"))
    if not session_data:
        logging.info("Session storage is empty, skipping restore")
        return

    # Add init script to restore sessionStorage before page loads
    script = f"""
        () => {{
            const storage = {json.dumps(session_data)};
            if (window.location.hostname.includes('microsoft') ||
                window.location.hostname.includes('office')) {{
                for (const [key, value] of Object.entries(storage)) {{
                    window.sessionStorage.setItem(key, value);
                }}
            }}
        }}
    """
    await context.add_init_script(script)
    logging.info(f"Session storage will be restored from {filepath}")


def get_storage_state_path() -> str:
    """Get path to storage state file for use with new_context()."""
    if not AUTH_STATE_FILE.exists():
        raise FileNotFoundError(
            f"Auth state not found at {AUTH_STATE_FILE}. "
            "Run 'python -m webenv.cli.setup_auth' first."
        )
    return str(AUTH_STATE_FILE)


async def copy_addin_auth_to_custom_url(context: BrowserContext, target_url: str):
    """
    Copy add-in auth cookie from dev.tryshortcut.ai to a custom URL (e.g., localhost).

    The OAuth flow always saves the better-auth.session_token cookie to dev.tryshortcut.ai,
    regardless of which source_url the add-in loads from. When using localhost as the
    source_url, we need to copy this cookie so the add-in can authenticate.

    Note: The add-in primarily authenticates via the authToken in localStorage, which is
    handled by copy_plugin_localstorage_to_target() in manifest_utils.py. This cookie copy
    is kept as a redundant safeguard in case some auth flows rely on the cookie.
    """
    from urllib.parse import urlparse

    logging.info(f"copy_addin_auth_to_custom_url called with target_url={target_url}")

    parsed = urlparse(target_url)
    target_host = parsed.hostname
    if not target_host:
        logging.warning(f"Could not parse target URL: {target_url}")
        return

    # Auth cookie is always saved to dev.tryshortcut.ai by the OAuth flow
    source_cookies = await context.cookies("https://dev.tryshortcut.ai")
    logging.info(f"Found {len(source_cookies)} cookies for dev.tryshortcut.ai")
    auth_cookies = [
        c for c in source_cookies if c["name"] == "better-auth.session_token"
    ]

    if not auth_cookies:
        logging.warning("No better-auth.session_token found on dev.tryshortcut.ai")
        # Debug: list all cookie names we do have
        cookie_names = [c["name"] for c in source_cookies]
        logging.warning(f"Available cookies: {cookie_names}")
        return

    cookie = auth_cookies[0]
    logging.info(f"Found auth cookie, copying to {target_host}")
    logging.info(
        f"Original cookie attrs: secure={cookie.get('secure')}, sameSite={cookie.get('sameSite')}, httpOnly={cookie.get('httpOnly')}"
    )

    # SameSite=None requires Secure=true in modern browsers
    # Since we're in an iframe (cross-origin), we need SameSite=None
    await context.add_cookies(
        [
            {
                "name": cookie["name"],
                "value": cookie["value"],
                "domain": target_host,
                "path": "/",
                "httpOnly": cookie.get("httpOnly", False),
                "secure": True,  # Required when sameSite=None
                "sameSite": "None",  # Required for cross-origin iframe
            }
        ]
    )
    logging.info(f"Copied auth cookie from dev.tryshortcut.ai to {target_host}")
