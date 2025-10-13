"""
UI Automation helpers for Excel and Shortcut add-on
Adapted from zweihander/ui.py with cross-platform keyboard/clipboard libraries
"""

import logging
import time
from typing import Any, Optional, Tuple

import pyautogui
import pyperclip
from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import (
    StaleElementReferenceException,
)
from selenium.webdriver.support.ui import WebDriverWait

logger = logging.getLogger(__name__)


def paste_into_focused(text: str) -> bool:
    """
    Put Unicode/emoji on the clipboard and paste with Ctrl+V.
    One key chord, no per-char typing, preserves exotic glyphs.
    """
    logger.info(f"Pasting text into focused element (length: {len(text)})")
    logger.debug(
        f"Text to paste: {text[:100]}..."
        if len(text) > 100
        else f"Text to paste: {text}"
    )

    pyperclip.copy(text)
    logger.debug("Text copied to clipboard")

    time.sleep(0.1)
    pyautogui.hotkey("ctrl", "v")
    logger.info("Paste command sent (Ctrl+V)")

    return True


def send_enter(delay: float = 0.2) -> None:
    """Send Enter key with optional delay"""
    logger.info(f"Sending Enter key (delay: {delay}s)")
    pyautogui.press("enter")
    logger.debug("Enter key pressed")
    time.sleep(delay)


def click_ribbon_button():
    """Click ribbon button using keyboard shortcut"""
    logger.info("Clicking Shortcut ribbon button (Alt+H+Y+2)")
    pyautogui.hotkey("alt", "h", "y", "2")
    logger.debug("Ribbon button keyboard shortcut sent")
    time.sleep(0.2)


def fetch_aid(root, aid: str, timeout: float = 5):
    """Fetch element by accessibility ID with timeout"""
    try:
        return WebDriverWait(root, timeout).until(
            lambda d: root.find_element(AppiumBy.ACCESSIBILITY_ID, aid)
        )
    except Exception as e:
        logger.debug(f"Error fetching aid '{aid}': {e}")
        return None


def get_element_with_retry(
    root, aid: str, max_retries: int = 3, timeout: float = 10
) -> Tuple[bool, Optional[Any]]:
    """
    Fetch element with automatic retry on stale reference.
    Returns element reference that's guaranteed fresh.
    """
    logger.info(
        f"Getting element '{aid}' with retry (max_retries={max_retries}, timeout={timeout}s)"
    )

    for attempt in range(max_retries):
        logger.debug(f"Attempt {attempt + 1}/{max_retries} to fetch element '{aid}'")

        try:
            element = fetch_aid(root, aid, timeout=timeout)
            if element is None:
                logger.warning(f"Element '{aid}' not found (returned None)")
                return False, None

            # Validate element is attached by accessing a property
            _ = element.is_displayed()
            logger.info(f"Element '{aid}' found and validated")
            return True, element

        except StaleElementReferenceException:
            if attempt < max_retries - 1:
                logger.warning(
                    f"Element '{aid}' went stale, retrying ({attempt + 1}/{max_retries})..."
                )
                continue
            logger.error(
                f"Element '{aid}' consistently stale after {max_retries} attempts"
            )
            return False, None
        except Exception as e:
            logger.error(f"Error getting element '{aid}': {e}", exc_info=True)
            return False, None

    logger.error(f"Failed to get element '{aid}' after {max_retries} attempts")
    return False, None


def try_detect_shortcut(driver, timeout: float = 15) -> Tuple[bool, Optional[Any]]:
    """
    Find the Shortcut task pane once and cache it.
    Uses multiple fallback strategies to locate the pane.
    """
    logger.info(f"Detecting Shortcut task pane (timeout={timeout}s)")

    # Look for the Chrome framework container (embedded webview)
    xpath = "//*[@FrameworkId='Chrome' or @ClassName='Chrome_WidgetWin_1']"
    logger.debug(f"Trying primary xpath: {xpath}")

    try:
        # NOTE: use CLASS_NAME instead of XPATH is much faster
        element = WebDriverWait(driver, timeout).until(
            lambda d: d.find_element(AppiumBy.CLASS_NAME, "Chrome_WidgetWin_1")
        )
        logger.info("Shortcut task pane found via primary Chrome framework xpath")
        return True, element
    except Exception:
        logger.warning("CLASS_NAME strategy failed, trying XPATH fallback")
        try:
            # NOTE: use XPATH is much slower, so give it more time
            element = WebDriverWait(driver, timeout * 2).until(
                lambda d: d.find_element(AppiumBy.XPATH, xpath)
            )
            logger.info("Shortcut task pane found via XPATH fallback")
            return True, element
        except Exception:
            logger.error("Failed to detect Shortcut task pane with all strategies")
            return False, None


# TODO: may not needed. keep it for now. should remove
# def try_detect_aid(driver, aid: str, timeout: float = 30) -> Tuple[bool, Optional[Any]]:
#     """Try to detect element by automation ID"""
#     logger.info(f"Detecting element by automation ID: '{aid}' (timeout={timeout}s)")

#     attempt = fetch_aid(driver, aid, timeout)

#     if attempt is not None:
#         logger.info(f"Element '{aid}' found by automation ID")
#         return True, attempt

#     logger.warning(f"Element '{aid}' not found by automation ID")
#     return False, None

# TODO: may not needed. keep it for now. should remove
# def try_detect_upload(driver, timeout: float = 5.0) -> Tuple[bool, Optional[Any]]:
#     """
#     UIA-only probe inside the Excel task pane for the Shortcut Upload File button
#     """
#     logger.info(f"Detecting upload file button (timeout={timeout}s)")

#     deadline = time.time() + timeout
#     queries = [
#         "//button[contains(text(), 'Attach file')]",
#         "//button[@name='Attach file']",
#         "//*[@FrameworkId='Chrome' and @Name='Attach file']",
#     ]

#     logger.debug(f"Using {len(queries)} xpath queries to locate upload button")
#     iterations = 0

#     while time.time() < deadline:
#         iterations += 1
#         for i, xp in enumerate(queries, 1):
#             try:
#                 el = driver.find_element("xpath", xp)
#                 if el is not None:
#                     logger.info(
#                         f"Upload button found via query {i}/{len(queries)} after {iterations} iterations"
#                     )
#                     return True, el
#             except Exception:
#                 pass
#         time.sleep(0.25)

#     logger.warning(
#         f"Upload button not found after {iterations} iterations ({timeout}s)"
#     )
#     return False, None


def wait_for_status(
    status_el,
    looking_for: str | list[str],
    timeout: float = 1800,
    parent=None,
):
    """
    Wait for status element to show target text.

    Args:
        status_el: The status element (or None to query from parent)
        looking_for: Target status text(s)
        timeout: Maximum wait time in seconds
        parent: Optional parent element to re-query from if stale
    """
    target = [looking_for] if isinstance(looking_for, str) else looking_for
    logger.info(f"Waiting for status to change to {target} (timeout={timeout}s)")

    deadline = time.time() + timeout
    tries = 3
    check_count = 0

    while time.time() < deadline:
        check_count += 1
        try:
            # Try to access the element
            current_status = status_el.text

            if check_count % 10 == 0:  # Log every 10 checks (every 20 seconds)
                logger.debug(
                    f"Status check {check_count}: current='{current_status}', target={target}"
                )

            if current_status in target:
                logger.info(
                    f"Status changed to '{current_status}' after {check_count} checks"
                )
                return True
        except Exception as e:
            if tries == 0:
                logger.error(f"Failed to re-query status element after retries: {e}")
                raise Exception(f"Failed to re-query status element: {e}")
            else:
                tries = tries - 1
                logger.warning(
                    f"Error accessing status element, {tries} tries remaining: {e}"
                )

        time.sleep(2)

    elapsed = time.time() - (deadline - timeout)
    logger.error(
        f"Status did not change to {target} after {elapsed:.1f}s ({check_count} checks)"
    )
    raise Exception(f"failed to see status change to {target} in {timeout} seconds")
