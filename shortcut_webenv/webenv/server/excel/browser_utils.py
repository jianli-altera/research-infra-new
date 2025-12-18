"""
Browser utilities for Excel Online automation.

Provides helper functions for:
- Building browser contexts with proper settings
- Navigating to Excel Online
- Opening blank workbooks
- Loading Excel add-ins
"""

import asyncio
import logging
import re
from typing import Callable, TypeVar

from playwright.async_api import Page
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from webenv.server.excel.constants import (
    ADDIN_MANIFEST_TEMPLATE_PATH,
    DEFAULT_USER_AGENT,
    DEFAULT_VIEWPORT,
    EXCEL_ONLINE_URL,
    VERCEL_BYPASS_TOKEN,
)

logging.basicConfig(level=logging.INFO)

T = TypeVar("T")


class MicrosoftLoginRequiredError(Exception):
    """Raised when navigation results in a redirect to Microsoft login page."""

    pass


def with_retry(
    max_attempts: int = 3,
    min_wait: int = 2,
    max_wait: int = 10,
) -> Callable:
    """
    Decorator for retry logic with exponential backoff.

    Args:
        max_attempts: Maximum number of retry attempts
        min_wait: Minimum wait time between retries (seconds)
        max_wait: Maximum wait time between retries (seconds)

    Returns:
        Decorated function with retry logic
    """
    return retry(
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential(multiplier=1, min=min_wait, max=max_wait),
        retry=retry_if_exception_type(Exception),
        before_sleep=lambda retry_state: logging.info(
            f"Retry #{retry_state.attempt_number} for {retry_state.fn.__name__} "
            f"after {retry_state.outcome.exception()}"
        ),
        reraise=True,
    )


async def build_browser_context(
    video_dir: str | None = None,
    storage_state: str | None = None,
) -> dict:
    """
    Build browser context options for Excel Online automation.

    Args:
        video_dir: Optional directory to record video
        storage_state: Optional path to saved auth state file

    Returns:
        dict: Context options to pass to browser.new_context()
    """
    context_options = {
        "viewport": DEFAULT_VIEWPORT,
        "user_agent": DEFAULT_USER_AGENT,
        "accept_downloads": True,
    }

    if video_dir:
        context_options["record_video_dir"] = video_dir
        context_options["record_video_size"] = DEFAULT_VIEWPORT

    if storage_state:
        context_options["storage_state"] = storage_state

    return context_options


def load_addin_manifest(
    source_url: str = "https://staging.plugin.shortcut.ai",
    template_path: str | None = None,
) -> str:
    """
    Load the addin manifest XML template and replace the SourceLocation URL.

    Args:
        source_url: The URL to use for the addin's SourceLocation.
                    Defaults to staging.plugin.shortcut.ai.
        template_path: Optional path to a custom template XML file.
                       If not provided, uses ADDIN_MANIFEST_TEMPLATE_PATH.

    Returns:
        str: The manifest XML content with the SourceLocation replaced.
    """
    from urllib.parse import urlparse

    path = template_path or ADDIN_MANIFEST_TEMPLATE_PATH
    xml_content = (
        path.read_text(encoding="utf-8")
        if hasattr(path, "read_text")
        else open(path, encoding="utf-8").read()
    )

    # Extract the origin (scheme + host) from source_url for AppDomains
    parsed = urlparse(source_url)
    source_origin = f"{parsed.scheme}://{parsed.netloc}"

    # Add source_url domain to AppDomains if not already present
    # Must check BEFORE modifying URLs, otherwise source_origin will already be in the content
    if source_origin not in xml_content:
        xml_content = re.sub(
            r"(<AppDomains>)",
            rf"\g<1>\n    <AppDomain>{source_origin}</AppDomain>",
            xml_content,
        )
        logging.info(f"Added {source_origin} to AppDomains")

    # Append Vercel protection bypass query params if token is available
    # x-vercel-set-bypass-cookie=samesitenone ensures the cookie works in cross-origin iframes
    # Use &amp; for XML compatibility
    final_url = source_url
    if VERCEL_BYPASS_TOKEN:
        separator = "&amp;" if "?" in source_url else "?"
        final_url = f"{source_url}{separator}x-vercel-protection-bypass={VERCEL_BYPASS_TOKEN}&amp;x-vercel-set-bypass-cookie=samesitenone"
        logging.info("Added Vercel protection bypass to source URL")

    # Replace the SourceLocation in DefaultSettings
    # Matches: <SourceLocation DefaultValue="..."/>
    xml_content = re.sub(
        r'(<DefaultSettings>\s*<SourceLocation DefaultValue=")[^"]*(")',
        rf"\g<1>{final_url}\g<2>",
        xml_content,
    )

    # Also replace Taskpane.Url in Resources section
    # Matches: <bt:Url id="Taskpane.Url" DefaultValue="..."/>
    xml_content = re.sub(
        r'(<bt:Url id="Taskpane\.Url" DefaultValue=")[^"]*(")',
        rf"\g<1>{final_url}\g<2>",
        xml_content,
    )

    logging.info(f"Loaded addin manifest with SourceLocation: {final_url}")
    return xml_content


@with_retry(max_attempts=3)
async def navigate_to_excel_online(page: Page, timeout: int = 60000) -> str:
    """
    Navigate to Excel Online home page.

    Returns the final URL after any redirects.
    """
    logging.info(f"Navigating to {EXCEL_ONLINE_URL}")
    await page.goto(EXCEL_ONLINE_URL, timeout=timeout, wait_until="domcontentloaded")
    logging.info(f"Page loaded. Current URL: {page.url}")
    return page.url


@with_retry(max_attempts=3)
async def open_workbook(
    page: Page, workbook_url: str = f"{EXCEL_ONLINE_URL}/new/", timeout: int = 60000
) -> str:
    """
    Open an Excel workbook by navigating to the given URL.

    Raises:
        MicrosoftLoginRequiredError: If redirected to Microsoft login page

    Returns:
        str: The URL of the workbook
    """
    logging.info(f"Navigating to {workbook_url}")
    await page.goto(workbook_url, timeout=timeout, wait_until="domcontentloaded")

    # Check if we were redirected to login page BEFORE waiting for Excel iframe
    current_url = page.url
    if "login.microsoftonline.com" in current_url or "login.live.com" in current_url:
        raise MicrosoftLoginRequiredError(f"Redirected to login: {current_url}")

    # Wait for the Excel editor to load in the iframe
    logging.info("Waiting for Excel editor to load...")
    await page.wait_for_selector('iframe[name="WacFrame_Excel_0"]', timeout=60000)

    logging.info(f"Workbook opened. URL: {page.url}")
    return page.url


@with_retry(max_attempts=3)
async def wait_for_excel_ready(page: Page, timeout: int = 30000):
    """
    Wait for Excel Online to be fully loaded and ready for interaction.

    Checks for the Excel iframe to be present and the Add-ins button to be visible.
    """
    logging.info("Waiting for Excel to be ready...")

    # Wait for the Excel iframe
    await page.wait_for_selector('iframe[name="WacFrame_Excel_0"]', timeout=timeout)

    # Get the frame and wait for the Add-ins button
    excel_frame = page.locator('iframe[name="WacFrame_Excel_0"]').content_frame

    # Wait for the Add-ins button as a sign the UI is ready
    await excel_frame.get_by_role("button", name="Add-ins").wait_for(
        state="visible", timeout=timeout
    )
    logging.info("Excel is ready")

    # Small additional wait for stability
    await asyncio.sleep(1)


@with_retry(max_attempts=15, min_wait=1, max_wait=3)
async def open_addin(page: Page, timeout: int = 3000):
    """
    Open the Shortcut Excel add-in.

    Clicks the Shortcut (Benchmark) button that appears in the Excel ribbon.
    The button may take up to ~30 seconds to load after page load, so this
    function retries multiple times.

    Args:
        page: Playwright page with Excel Online workbook loaded
        timeout: Timeout for waiting for UI elements
    """
    logging.info("Opening Shortcut add-in...")

    # Dismiss "Not now" popup in Excel iframe if present
    try:
        excel_frame = page.locator('iframe[name="WacFrame_Excel_0"]').content_frame
        if excel_frame:
            not_now_btn = excel_frame.locator('text="Not now"')
            if await not_now_btn.is_visible():
                logging.info(
                    "Clicking 'Not now' button in Excel iframe to dismiss popup"
                )
                await not_now_btn.click()
    except Exception as e:
        logging.warning(f"Error clicking 'Not now' button: {e}")

    # Get the Excel iframe and click the Shortcut button directly
    excel_frame = page.locator('iframe[name="WacFrame_Excel_0"]').content_frame

    logging.info("Pressing Escape to dismiss any popups...")
    # press escape in excel frame - use locator.press() since FrameLocator doesn't have keyboard
    await excel_frame.locator("body").press("Escape")

    shortcut_btn = excel_frame.get_by_role("button", name="Shortcut (Benchmark)")

    logging.info("Waiting for Shortcut (Benchmark) button...")
    await shortcut_btn.wait_for(state="visible", timeout=timeout)

    logging.info("Clicking Shortcut (Benchmark) button...")
    await shortcut_btn.click()

    logging.info("Add-in opened successfully")


@with_retry(max_attempts=3)
async def wait_for_addin_ready(page: Page, timeout: int = 30000):
    """
    Wait for the Shortcut add-in to be fully loaded.

    Looks for the add-in iframe inside the Excel frame. The add-in iframe
    can be hosted at shortcut.ai (production/staging) or localhost (development).
    """
    logging.info("Waiting for add-in to be ready...")

    excel_frame = page.locator('iframe[name="WacFrame_Excel_0"]').content_frame

    # Match add-in iframe by src URL:
    # - Any URL containing "shortcut.ai" (production/staging)
    # - Any localhost URL (http/https, any port)
    addin_iframe_selector = (
        'iframe[src*="shortcut.ai"], '
        'iframe[src^="https://localhost"], '
        'iframe[src^="http://localhost"]'
    )

    await excel_frame.locator(addin_iframe_selector).wait_for(
        state="attached",
        timeout=timeout,
    )
    logging.info("Add-in iframe found")

    await asyncio.sleep(1)


class ShortcutAutomationNotAvailableError(Exception):
    """Raised when shortcutAutomation API is not available in the add-in."""

    pass


@retry(
    stop=stop_after_attempt(10),
    wait=wait_exponential(multiplier=1, min=1, max=5),
    retry=retry_if_exception_type(ShortcutAutomationNotAvailableError),
    before_sleep=lambda retry_state: logging.info(
        f"Waiting for shortcutAutomation API (attempt {retry_state.attempt_number})..."
    ),
    reraise=True,
)
async def wait_for_shortcut_automation(addin_frame) -> bool:
    """
    Wait for the shortcutAutomation API to become available in the add-in.

    The API may take a moment to initialize after the add-in loads.
    This function retries with exponential backoff until the API is available.

    Args:
        addin_frame: The add-in iframe Frame object

    Returns:
        True if the API is available

    Raises:
        ShortcutAutomationNotAvailableError: If API is not available after retries
    """
    is_available = await addin_frame.evaluate(
        "() => typeof window.shortcutAutomation !== 'undefined'"
    )

    if not is_available:
        raise ShortcutAutomationNotAvailableError(
            "shortcutAutomation API not available in add-in"
        )

    logging.info("shortcutAutomation API is available")
    return True


async def get_addin_frame(page: Page):
    """
    Get the add-in iframe from an Excel Online page.

    The add-in iframe is nested inside the Excel iframe. This helper
    navigates through both frames.

    Args:
        page: Playwright page with Excel Online workbook loaded

    Returns:
        Frame object for the add-in iframe (supports .evaluate())
    """
    # Find the add-in iframe and get its src to locate the actual Frame
    excel_frame = page.locator('iframe[name="WacFrame_Excel_0"]').content_frame
    addin_iframe_selector = (
        'iframe[src*="shortcut.ai"], '
        'iframe[src^="https://localhost"], '
        'iframe[src^="http://localhost"]'
    )
    addin_locator = excel_frame.locator(addin_iframe_selector)
    addin_src = await addin_locator.get_attribute("src")

    # Find the actual Frame object by matching the URL
    # The frame URL might not include query params, or may just be the origin
    # Try multiple matching strategies
    from urllib.parse import urlparse

    parsed = urlparse(addin_src)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    for frame in page.frames:
        # Exact match
        if frame.url == addin_src:
            return frame
        # Origin match (frame URL is just the base domain)
        if frame.url == origin or frame.url == origin + "/":
            return frame
        # Frame URL starts with the origin (handles path variations)
        if frame.url.startswith(origin):
            return frame

    raise RuntimeError(
        f"Could not find frame with URL: {addin_src} among frames {page.frames}"
    )


async def run_query_in_addin(
    page: Page,
    query: str,
    timeout_ms: int = 600000,
    agent_mode: str = "action",
    file_uploads: list[str] | None = None,
) -> dict:
    """
    Run a query in the Shortcut add-in and wait for completion.

    Uses window.shortcutAutomation.runQuery() which is available
    in the add-in iframe.

    Args:
        page: Playwright page with Excel Online and add-in loaded
        query: The query text to run
        timeout_ms: Timeout in milliseconds (default: 10 minutes)
        agent_mode: "action" or "chat" mode

    Returns:
        dict with keys:
            - success: bool
            - error: str (if failed)
            - message: str (if successful)
    """
    logging.info(f"Running query: {query}")

    addin_frame = await get_addin_frame(page)

    # Wait for shortcutAutomation API to be available (retries automatically)
    await wait_for_shortcut_automation(addin_frame)

    config = {
        "mode": agent_mode,
        "timeoutMs": timeout_ms,
    }

    # Add supplementary file attachments if provided (URLs to fetch)
    if file_uploads:
        config["attachFiles"] = file_uploads
        logging.info(
            f"Query includes {len(file_uploads)} supplementary file(s): {file_uploads}"
        )

    result = await addin_frame.evaluate(
        """
        async (args) => {
            try {
                const result = await window.shortcutAutomation.runQuery(args.query, args.config);
                return result;
            } catch (error) {
                return {
                    success: false,
                    error: error.message || String(error)
                };
            }
        }
        """,
        {"query": query, "config": config},
    )

    if result.get("success"):
        logging.info(f"Query completed successfully: {query}")
    else:
        logging.error(f"Query failed: {result.get('error', 'Unknown error')}")

    return result


async def get_thread_data_from_addin(page: Page) -> dict:
    """
    Get conversation/thread data from the Shortcut add-in.

    Uses window.shortcutAutomation.getThreadData() which returns:
    - conversation: Object with id, name, messages, createdAt, lastUpdatedAt
    - consoleErrors: Array of captured console errors

    Note: generateShareLink() is not implemented in the addin
    (Excel manages the workbook, so share links aren't applicable).

    Args:
        page: Playwright page with Excel Online and add-in loaded

    Returns:
        dict with keys:
            - success: bool
            - conversation: dict (if successful)
            - consoleErrors: list (if successful)
            - error: str (if failed)
    """
    logging.info("Getting thread data from add-in...")

    addin_frame = await get_addin_frame(page)

    # Wait for shortcutAutomation API to be available (retries automatically)
    await wait_for_shortcut_automation(addin_frame)

    result = await addin_frame.evaluate(
        """
        async () => {
            try {
                // getThreadData returns conversation and consoleErrors
                const result = await window.shortcutAutomation.getThreadData();
                return result;
            } catch (error) {
                return {
                    success: false,
                    error: error.message || String(error)
                };
            }
        }
        """
    )

    if result.get("success"):
        conversation = result.get("conversation", {})
        message_count = len(conversation.get("messages", []))
        logging.info(f"Thread data retrieved: {message_count} messages")
    else:
        logging.error(
            f"Failed to get thread data: {result.get('error', 'Unknown error')}"
        )

    return result
