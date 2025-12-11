"""
Authentication utilities for Microsoft/Excel Online sessions.

Handles saving and restoring browser auth state including:
- Cookies and localStorage (via Playwright's storageState)
- sessionStorage (requires manual handling)
- Automated Microsoft login
- Automated add-in manifest upload via Office UI
- Automated add-in authentication via Shortcut API
"""

import asyncio
import json
import logging
from pathlib import Path

from playwright.async_api import BrowserContext, Page
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from webenv.server.excel.constants import (
    ADDIN_AUTH_BASE_URL,
    ADDIN_EMAIL,
    ADDIN_MANIFEST_TEMPLATE_PATH,
    ADDIN_PASSWORD,
    AUTH_DIR,
    AUTH_STATE_FILE,
    SERVICE_ACCOUNT_EMAIL,
    SERVICE_ACCOUNT_PASSWORD,
    SESSION_STORAGE_FILE,
    SHORTCUT_BYPASS_TOKEN,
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


async def do_microsoft_login(page: Page) -> None:
    """
    Perform automated Microsoft login using service account credentials.

    Requires SERVICE_ACCOUNT_EMAIL and SERVICE_ACCOUNT_PASSWORD environment variables.
    This navigates through the Microsoft login flow, entering credentials and
    handling the "Stay signed in?" dialog.
    """
    logging.info("Starting Microsoft login...")

    # Click sign-in button
    logging.info("Clicking sign-in button...")
    await page.get_by_test_id("0100").click()

    # Enter email
    logging.info(f"Entering email: {SERVICE_ACCOUNT_EMAIL}")
    await page.get_by_role("textbox", name="Enter your email, phone, or").fill(
        SERVICE_ACCOUNT_EMAIL
    )

    # Click Next
    logging.info("Clicking Next button...")
    await page.get_by_role("button", name="Next").click()
    await page.wait_for_selector("#i0118", timeout=30000)

    # Enter password
    logging.info("Entering password...")
    await page.locator("#i0118").fill(SERVICE_ACCOUNT_PASSWORD)

    # Click Sign In
    logging.info("Clicking Sign In button...")
    await page.get_by_role("button", name="Sign in").click()
    await page.wait_for_selector('input[type="checkbox"]', timeout=30000)

    # Handle "Stay signed in?" dialog
    logging.info("Handling 'Stay signed in?' dialog...")
    await page.get_by_role("checkbox", name="Don't show this again").check()
    await page.get_by_role("button", name="Yes").click()

    logging.info("Microsoft login complete")


class AddinsMenuNotVisibleError(Exception):
    """Raised when the Add-ins menu is not visible after clicking."""

    pass


@retry(
    stop=stop_after_attempt(30),
    wait=wait_exponential(multiplier=1, min=1, max=3),
    retry=retry_if_exception_type(AddinsMenuNotVisibleError),
    before_sleep=lambda retry_state: logging.info(
        f"Waiting for Add-ins menu (attempt {retry_state.attempt_number})..."
    ),
    reraise=True,
)
async def _click_addins_until_menu_visible(excel_frame_locator) -> None:
    """
    Click the Add-ins button until the Advanced... menu item becomes visible.

    The Add-ins button may be visible but not interactive immediately after
    Excel loads, so we retry clicking until the menu appears.
    """
    addins_button = excel_frame_locator.get_by_role("button", name="Add-ins")
    advanced_menu = excel_frame_locator.get_by_role("menuitem", name="Advanced...")

    try:
        await advanced_menu.wait_for(state="visible", timeout=3000)
        logging.info("Add-ins menu visible")
    except Exception:
        try:
            await addins_button.click()
        except Exception:
            pass
        raise AddinsMenuNotVisibleError("Add-ins menu not visible")


async def upload_manifest_via_ui(
    page: Page, excel_frame_locator, manifest_path: Path = None
) -> None:
    """
    Upload a manifest file via the Office Add-ins UI.

    This automates the manual add-in upload process through the Office dialog,
    which properly registers the add-in with Office's session management.

    Args:
        page: The Playwright page object (needed for file chooser events)
        excel_frame_locator: The content frame locator for the Excel iframe
        manifest_path: Path to the manifest XML file (defaults to ADDIN_MANIFEST_TEMPLATE_PATH)

    Steps:
    1. Click Add-ins button in ribbon (with retries - button may be visible but not interactive)
    2. Click "Advanced..." menu item
    3. In the add-ins dialog iframe, click "Upload My Add-in"
    4. Click "Browse..." and set the file via filechooser
    5. Click "Upload"
    """
    if manifest_path is None:
        manifest_path = ADDIN_MANIFEST_TEMPLATE_PATH

    logging.info(f"Uploading manifest via Office UI: {manifest_path}")

    # Step 1: Click Add-ins button until menu appears
    logging.info("Clicking Add-ins button (with retries)...")
    await _click_addins_until_menu_visible(excel_frame_locator)

    # Step 2: Click "Advanced..." menu item
    logging.info("Clicking Advanced... menu item...")
    advanced_menu = excel_frame_locator.get_by_role("menuitem", name="Advanced...")
    await advanced_menu.click()

    # Step 3: Find the add-ins dialog iframe using partial name match
    logging.info("Looking for add-ins dialog iframe...")
    addin_dialog_frame = excel_frame_locator.locator(
        'iframe[name^="_xdm_0"]'
    ).content_frame

    # Step 4: Click "Upload My Add-in" (#UploadMenuInner)
    logging.info("Clicking #UploadMenuInner...")
    await addin_dialog_frame.locator("#UploadMenuInner").click()

    # Step 5: Click "Browse..." and set the file via filechooser event
    logging.info(f"Setting manifest file: {manifest_path}")

    # Set up filechooser listener BEFORE clicking Browse
    async with page.expect_file_chooser() as fc_info:
        await addin_dialog_frame.get_by_role("button", name="Browse...").click()
    filechooser = await fc_info.value
    await filechooser.set_files(str(manifest_path))

    # Step 6: Click "Upload" button
    logging.info("Clicking Upload button...")
    await addin_dialog_frame.get_by_role("button", name="Upload").click()

    # Wait for the dialog to close and add-in to load
    logging.info("Waiting for manifest upload to complete...")
    await asyncio.sleep(3)

    logging.info("Manifest upload complete")


async def save_debug_state(
    context: BrowserContext, page: Page, state_dir: Path, label: str
) -> None:
    """
    Save complete browser state for debugging purposes.

    Captures cookies, localStorage, sessionStorage, frame info, screenshot, and HTML.
    Useful for diagnosing authentication and add-in loading issues.

    Args:
        context: The Playwright browser context
        page: The current page
        state_dir: Directory to save state files to
        label: A descriptive label for logging
    """
    state_dir.mkdir(parents=True, exist_ok=True)

    # Save storage state (cookies + localStorage)
    storage_state_path = state_dir / "storage_state.json"
    await context.storage_state(path=str(storage_state_path))
    logging.info(f"Saved storage state to {storage_state_path}")

    # Save session storage
    session_storage = await page.evaluate("() => JSON.stringify(sessionStorage)")
    session_path = state_dir / "session_storage.json"
    session_path.write_text(session_storage, encoding="utf-8")
    logging.info(f"Saved session storage to {session_path}")

    # Save all frame URLs for debugging
    frame_info = []
    for frame in page.frames:
        frame_info.append(
            {
                "name": frame.name,
                "url": frame.url,
            }
        )
    frames_path = state_dir / "frames.json"
    frames_path.write_text(json.dumps(frame_info, indent=2), encoding="utf-8")
    logging.info(f"Saved frame info to {frames_path}")

    # Take screenshot
    screenshot_path = state_dir / "screenshot.png"
    await page.screenshot(path=str(screenshot_path), full_page=True)
    logging.info(f"Saved screenshot to {screenshot_path}")

    # Save page HTML
    html_path = state_dir / "page.html"
    html_content = await page.content()
    html_path.write_text(html_content, encoding="utf-8")
    logging.info(f"Saved page HTML to {html_path}")

    logging.info(f"\n{'=' * 60}")
    logging.info(f"DEBUG STATE SAVED: {label}")
    logging.info(f"Directory: {state_dir}")
    logging.info(f"{'=' * 60}\n")


async def authenticate_addin(
    page: Page,
    base_url: str | None = None,
    email: str | None = None,
    password: str | None = None,
    vercel_bypass_token: str | None = None,
) -> str:
    """
    Authenticate to the Shortcut add-in and get a JWT token.

    This bypasses browser cross-origin restrictions by using page.request
    which maintains its own cookie jar separate from the browser.

    Args:
        page: Playwright page instance
        base_url: The web app URL (defaults to ADDIN_AUTH_BASE_URL)
        email: User email for sign-in (defaults to ADDIN_EMAIL)
        password: User password (defaults to ADDIN_PASSWORD)
        vercel_bypass_token: Optional Vercel protection bypass token (defaults to SHORTCUT_BYPASS_TOKEN)

    Returns:
        JWT token for the add-in

    Raises:
        Exception: If sign-in or token request fails
    """
    base_url = base_url or ADDIN_AUTH_BASE_URL
    email = email or ADDIN_EMAIL
    password = password or ADDIN_PASSWORD
    vercel_bypass_token = (
        vercel_bypass_token
        if vercel_bypass_token is not None
        else SHORTCUT_BYPASS_TOKEN
    )

    if not email or not password:
        raise ValueError(
            "ADDIN_EMAIL (BETTER_AUTH_EMAIL) and ADDIN_PASSWORD (BETTER_AUTH_PASSWORD) must be set"
        )

    headers: dict[str, str] = {
        "Origin": base_url,
        "Content-Type": "application/json",
    }

    if vercel_bypass_token:
        headers["x-vercel-protection-bypass"] = vercel_bypass_token

    # Step 1: Sign in - Playwright stores the session cookie automatically
    logging.info(f"Signing in to {base_url}/api/auth/sign-in/email...")
    sign_in_response = await page.request.post(
        f"{base_url}/api/auth/sign-in/email",
        data={"email": email, "password": password},
        headers=headers,
    )

    if not sign_in_response.ok:
        body = await sign_in_response.text()
        raise Exception(f"Sign-in failed: {sign_in_response.status} - {body}")

    logging.info("Sign-in successful, session cookie stored")

    # Step 2: Get JWT - Playwright sends the stored session cookie
    logging.info(f"Requesting backend token from {base_url}/api/auth/backend-token...")
    token_headers = {}
    if vercel_bypass_token:
        token_headers["x-vercel-protection-bypass"] = vercel_bypass_token

    token_response = await page.request.post(
        f"{base_url}/api/auth/backend-token",
        headers=token_headers if token_headers else None,
    )

    if not token_response.ok:
        body = await token_response.text()
        raise Exception(
            f"Backend token request failed: {token_response.status} - {body}"
        )

    data = await token_response.json()
    token = data.get("token")

    if not token:
        raise Exception(f"No token in response: {data}")

    logging.info(f"Got JWT token (length: {len(token)})")
    return token


async def inject_token_into_addin(page: Page, token: str) -> bool:
    """
    Inject the JWT token into the add-in's localStorage.

    Finds the add-in iframe and sets the authToken in its localStorage.

    Args:
        page: Playwright page with Excel Online and add-in loaded
        token: JWT token to inject

    Returns:
        True if successful, False otherwise
    """
    from webenv.server.excel.browser_utils import get_addin_frame

    try:
        addin_frame = await get_addin_frame(page)
        logging.info(f"DEBUG: addin_frame = {addin_frame}")
        await addin_frame.evaluate(
            """(token) => {
                localStorage.setItem('authToken', token);
                console.log('[auth_utils] Token injected into localStorage');
            }""",
            token,
        )
        logging.info("Token injected into add-in localStorage")
        return True
    except Exception as e:
        logging.error(f"Failed to inject token: {e}")
        return False


async def authenticate_and_inject_token(page: Page) -> str:
    """
    Complete add-in authentication: get JWT token, inject it, reload, and reopen.

    This is a convenience function that combines authenticate_addin,
    inject_token_into_addin, and the reload/reopen flow needed for the
    add-in to pick up the token.

    Args:
        page: Playwright page with Excel Online and add-in loaded

    Returns:
        The JWT token that was injected

    Raises:
        Exception: If authentication or injection fails
    """
    from webenv.server.excel.browser_utils import (
        open_addin,
        wait_for_addin_ready,
        wait_for_excel_ready,
    )

    token = await authenticate_addin(page)
    success = await inject_token_into_addin(page, token)
    if not success:
        raise Exception("Failed to inject token into add-in")

    # Reload page and reopen add-in to pick up the token
    logging.info("Reloading page to pick up token...")
    await page.reload(wait_until="domcontentloaded")

    # Wait for Excel to be ready again
    await wait_for_excel_ready(page)

    # Reopen the add-in
    logging.info("Reopening add-in...")
    await open_addin(page)
    await wait_for_addin_ready(page)
    logging.info("Add-in reopened - should now be authenticated")

    return token


async def setup_base_auth_state(
    browser,
    source_url: str,
    headless: bool = False,
) -> None:
    """
    Complete flow to create the base auth state for Excel Online benchmarking.

    This performs the full setup:
    1. Login to Microsoft
    2. Open a workbook
    3. Upload manifest via Office UI (this properly registers the add-in)
    4. Open add-in
    5. Authenticate add-in
    6. Save final auth state (this is the base state for all benchmarks)

    Args:
        browser: Playwright browser instance
        source_url: The add-in source URL (e.g., "https://staging.plugin.shortcut.ai")
        headless: Whether running in headless mode (affects wait behavior)

    Returns:
        None (saves auth state to AUTH_DIR)
    """
    from webenv.server.excel.browser_utils import (
        load_addin_manifest,
        open_addin,
        open_workbook,
        wait_for_addin_ready,
        wait_for_excel_ready,
    )
    from webenv.server.excel.constants import (
        DEFAULT_USER_AGENT,
        DEFAULT_VIEWPORT,
        EXCEL_ONLINE_URL,
    )

    # Validate credentials
    if not SERVICE_ACCOUNT_EMAIL or not SERVICE_ACCOUNT_PASSWORD:
        raise ValueError(
            "SERVICE_ACCOUNT_EMAIL and SERVICE_ACCOUNT_PASSWORD must be set"
        )

    if not ADDIN_EMAIL or not ADDIN_PASSWORD:
        raise ValueError("ADDIN_EMAIL and ADDIN_PASSWORD must be set")

    # Create auth directory
    AUTH_DIR.mkdir(parents=True, exist_ok=True)

    # Phase 1: Microsoft Login
    logging.info("=== PHASE 1: MICROSOFT LOGIN ===")

    context = await browser.new_context(
        viewport=DEFAULT_VIEWPORT,
        user_agent=DEFAULT_USER_AGENT,
    )
    page = await context.new_page()

    try:
        # Navigate to Excel Online
        logging.info(f"Navigating to {EXCEL_ONLINE_URL}")
        await page.goto(EXCEL_ONLINE_URL, timeout=120000, wait_until="domcontentloaded")

        # Perform Microsoft login
        await do_microsoft_login(page)

        # Wait for Excel Online to load
        logging.info("Waiting for Excel Online to fully load...")
        await asyncio.sleep(3)

        # Phase 2: Open workbook and upload manifest via UI
        logging.info("=== PHASE 2: UPLOAD MANIFEST VIA UI ===")

        # Open new workbook
        logging.info("Opening new workbook...")
        await open_workbook(page)
        await wait_for_excel_ready(page)

        # Get the Excel frame for manifest upload
        excel_frame_locator = page.locator(
            'iframe[name="WacFrame_Excel_0"]'
        ).content_frame

        # Generate manifest with the source URL and save to temp file
        logging.info(f"Generating manifest with source URL: {source_url}")
        manifest_xml = load_addin_manifest(source_url)
        temp_manifest_path = AUTH_DIR / "temp_manifest.xml"
        temp_manifest_path.write_text(manifest_xml, encoding="utf-8")

        # Upload manifest via Office UI
        logging.info("Uploading manifest via Office Add-ins UI...")
        await upload_manifest_via_ui(page, excel_frame_locator, temp_manifest_path)

        # Phase 3: Open and authenticate add-in
        logging.info("=== PHASE 3: OPEN AND AUTHENTICATE ADD-IN ===")

        # Open the add-in
        logging.info("Opening add-in...")
        await open_addin(page)

        # Wait for add-in to be ready
        await wait_for_addin_ready(page)

        # Authenticate add-in
        token = await authenticate_addin(page)

        # Inject token into add-in
        success = await inject_token_into_addin(page, token)
        if success:
            logging.info("Token injected successfully")
        else:
            logging.warning("Token injection failed - auth state may be incomplete")

        # Reload page and reopen add-in to pick up the token
        logging.info("Reloading page to pick up token...")
        await page.reload(wait_until="domcontentloaded")

        # Wait for Excel to be ready again
        await wait_for_excel_ready(page)

        # Reopen the add-in
        logging.info("Reopening add-in...")
        await open_addin(page)
        await wait_for_addin_ready(page)
        logging.info("Add-in reopened - should now be authenticated")

        # Save final auth state (with add-in token)
        logging.info("=== SAVING AUTH STATE ===")
        await save_auth_state(context, page)

        # Take a screenshot
        screenshot_path = AUTH_DIR / "logged_in_screenshot.png"
        await page.screenshot(path=str(screenshot_path))
        logging.info(f"Screenshot saved to {screenshot_path}")

        # Clean up temp manifest
        if temp_manifest_path.exists():
            temp_manifest_path.unlink()

        logging.info("=== AUTH SETUP COMPLETE ===")
        logging.info(f"Auth files saved to: {AUTH_DIR}")

    finally:
        await context.close()


async def load_base_state_with_custom_url(
    browser,
    source_url: str,
) -> tuple:
    """
    Load the base auth state with a custom add-in source URL.

    This is the second phase of the auth flow - use after setup_base_auth_state
    has been run once to create the base state.

    1. Loads the saved base auth state
    2. Modifies the manifest XML to use the custom source URL
    3. Opens a new workbook with the add-in
    4. Authenticates the add-in

    Args:
        browser: Playwright browser instance
        source_url: Custom add-in source URL (e.g., "https://localhost:4000")

    Returns:
        Tuple of (context, page) - caller is responsible for closing
    """
    from webenv.server.excel.browser_utils import (
        open_addin,
        open_workbook,
        wait_for_addin_ready,
        wait_for_excel_ready,
    )
    from webenv.server.excel.constants import (
        DEFAULT_USER_AGENT,
        DEFAULT_VIEWPORT,
    )
    from webenv.server.excel.manifest_utils import load_storage_state_with_addin

    logging.info(f"Loading base state with custom URL: {source_url}")

    # Load storage state with custom manifest URL
    storage_state = load_storage_state_with_addin(source_url)

    # Create new context with the modified storage state
    context = await browser.new_context(
        viewport=DEFAULT_VIEWPORT,
        user_agent=DEFAULT_USER_AGENT,
        storage_state=storage_state,
    )
    page = await context.new_page()

    # Open a new workbook
    logging.info("Opening new workbook...")
    await open_workbook(page)

    # Wait for Excel to be ready
    await wait_for_excel_ready(page)

    # Open the add-in
    logging.info("Opening add-in...")
    await open_addin(page)

    # Wait for add-in to be ready
    await wait_for_addin_ready(page)

    # Authenticate the add-in
    logging.info("Authenticating add-in...")
    await authenticate_and_inject_token(page)

    logging.info("Add-in ready with custom URL")
    return context, page


async def setup_base_auth_state_headless(
    browser,
    source_url: str,
    page: Page | None = None,
    context: BrowserContext | None = None,
) -> None:
    """
    Complete flow to create the base auth state in headless/Modal environment.

    Similar to setup_base_auth_state but designed to work within an existing
    session context. If auth is required, performs full Phase 1 setup and
    saves auth state to AUTH_DIR (which should point to the volume).

    This performs:
    1. Login to Microsoft (if page shows login)
    2. Open a workbook
    3. Upload manifest via Office UI
    4. Save auth state to volume

    Note: Does NOT authenticate the add-in or inject tokens - that's done
    per-session in Phase 2.

    Args:
        browser: Playwright browser instance
        source_url: The add-in source URL (e.g., "https://staging.tryshortcut.ai")
        page: Optional existing page that showed login required
        context: Optional existing context

    Returns:
        None (saves auth state to AUTH_DIR)
    """
    from webenv.server.excel.browser_utils import (
        load_addin_manifest,
        open_workbook,
        wait_for_excel_ready,
    )
    from webenv.server.excel.constants import (
        DEFAULT_USER_AGENT,
        DEFAULT_VIEWPORT,
        EXCEL_ONLINE_URL,
    )

    # Validate credentials
    if not SERVICE_ACCOUNT_EMAIL or not SERVICE_ACCOUNT_PASSWORD:
        raise ValueError(
            "SERVICE_ACCOUNT_EMAIL and SERVICE_ACCOUNT_PASSWORD must be set"
        )

    # Create auth directory if needed
    AUTH_DIR.mkdir(parents=True, exist_ok=True)

    # Create new context if not provided
    close_context = False
    if context is None:
        context = await browser.new_context(
            viewport=DEFAULT_VIEWPORT,
            user_agent=DEFAULT_USER_AGENT,
        )
        close_context = True

    if page is None:
        page = await context.new_page()

    try:
        logging.info("=== AUTO-AUTH: MICROSOFT LOGIN ===")

        # Check if we're already on login page, otherwise navigate
        current_url = page.url
        if (
            "login.microsoftonline.com" not in current_url
            and "login.live.com" not in current_url
        ):
            logging.info(f"Navigating to {EXCEL_ONLINE_URL}")
            await page.goto(
                EXCEL_ONLINE_URL, timeout=120000, wait_until="domcontentloaded"
            )

        # Perform Microsoft login
        await do_microsoft_login(page)

        # Wait for Excel Online to load
        logging.info("Waiting for Excel Online to fully load...")
        await asyncio.sleep(3)

        logging.info("=== AUTO-AUTH: UPLOAD MANIFEST VIA UI ===")

        # Open new workbook
        logging.info("Opening new workbook...")
        await open_workbook(page)
        await wait_for_excel_ready(page)

        # Get the Excel frame for manifest upload
        excel_frame_locator = page.locator(
            'iframe[name="WacFrame_Excel_0"]'
        ).content_frame

        # Generate manifest with the source URL and save to temp file
        logging.info(f"Generating manifest with source URL: {source_url}")
        manifest_xml = load_addin_manifest(source_url)
        temp_manifest_path = AUTH_DIR / "temp_manifest.xml"
        temp_manifest_path.write_text(manifest_xml, encoding="utf-8")

        # Upload manifest via Office UI
        logging.info("Uploading manifest via Office Add-ins UI...")
        await upload_manifest_via_ui(page, excel_frame_locator, temp_manifest_path)

        # Save auth state (Microsoft auth only - add-in auth done per-session)
        logging.info("=== AUTO-AUTH: SAVING BASE STATE ===")
        await save_auth_state(context, page)

        # Take a screenshot for debugging
        screenshot_path = AUTH_DIR / "auto_auth_screenshot.png"
        await page.screenshot(path=str(screenshot_path))
        logging.info(f"Screenshot saved to {screenshot_path}")

        # Clean up temp manifest
        if temp_manifest_path.exists():
            temp_manifest_path.unlink()

        logging.info("=== AUTO-AUTH COMPLETE ===")
        logging.info(f"Auth files saved to: {AUTH_DIR}")

    finally:
        if close_context:
            await context.close()
