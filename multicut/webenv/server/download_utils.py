"""Download utilities for checkpoint management"""

import aiofiles
import asyncio
import logging
import os
import time
from typing import Dict, Optional, Tuple

from fastapi import HTTPException
from playwright.async_api import Page

from multicut.webenv.server.browser_utils import page_retry
from multicut.webenv.server.error_utils import capture_error_screenshot


async def _download_file_from_automation_api(
    page: Page, session_id: str
) -> Tuple[bytes, str]:
    """
    Internal helper to download file using window.shortcutAutomation.download() API.

    Args:
        page: The Playwright page object
        session_id: The session ID (for logging)

    Returns:
        Tuple of (file_bytes, file_name)

    Raises:
        Exception: If download fails with error details from the API
    """
    logging.info(f"Downloading file via automation API for {session_id}")

    # Use the shortcut automation API to download the file
    result = await page.evaluate(
        """
        async () => {
            const result = await window.shortcutAutomation.download();
            if (!result.success) {
                return result;
            }

            // Convert Blob to ArrayBuffer for transfer
            const arrayBuffer = await result.file.arrayBuffer();
            return {
                success: true,
                fileName: result.fileName,
                fileData: Array.from(new Uint8Array(arrayBuffer))
            };
        }
        """
    )

    if not result.get("success"):
        error_msg = result.get("error", "Unknown error during download")
        logging.error(f"Download failed for {session_id}: {error_msg}")
        raise Exception(error_msg)

    # Convert the array back to bytes
    file_bytes = bytes(result["fileData"])
    file_name = result.get("fileName", f"checkpoint_{session_id}.xlsx")

    return file_bytes, file_name


# Legacy download functions for backwards compatibility with older frontends
async def validate_download_button(
    page: Page, session_id: str, sessions: Dict, raise_on_error: bool = False
) -> bool:
    """
    Check if download button is available and enabled (legacy method).

    This function is used for backwards compatibility with older frontend versions
    that don't support window.shortcutAutomation API.

    Args:
        page: The Playwright page object
        session_id: The session ID (for logging)
        sessions: The global sessions dictionary (for screenshot capture)
        raise_on_error: If True, raises HTTPException with diagnostics on error.
                       If False, returns False and logs warning.

    Returns:
        True if button is ready, False otherwise

    Raises:
        HTTPException: If raise_on_error=True and button not available/enabled
    """
    try:
        # Check if button exists at all (even if disabled)
        any_download_button = await page.query_selector(
            'button:has-text("Download Result")'
        )

        if not any_download_button:
            error_msg = "Download button not found on page. The session may not be properly initialized."
            if raise_on_error:
                logging.error(f"{error_msg} for {session_id}")
                diagnostic_paths = await capture_error_screenshot(
                    sessions, session_id, "download_button_not_found"
                )
                error_detail = error_msg
                if diagnostic_paths:
                    error_detail = f"{error_detail} (screenshot: {diagnostic_paths.get('screenshot')})"
                raise HTTPException(status_code=400, detail=error_detail)
            else:
                logging.info(f"{error_msg} for {session_id}")
                return False

        # Get button text and disabled state
        button_text = await any_download_button.text_content()
        is_disabled = await any_download_button.get_attribute("disabled")

        logging.info(
            f"Download button found for {session_id}. Text: '{button_text}', Disabled: {is_disabled}"
        )

        # Check if button is disabled
        if is_disabled is not None:
            error_msg = f"Download button is disabled. Make sure a query has completed successfully first. Button shows: '{button_text}'"
            if raise_on_error:
                logging.warning(f"{error_msg} for {session_id}")
                diagnostic_paths = await capture_error_screenshot(
                    sessions, session_id, "download_button_disabled"
                )
                error_detail = error_msg
                if diagnostic_paths:
                    error_detail = f"{error_detail} (screenshot: {diagnostic_paths.get('screenshot')})"
                raise HTTPException(status_code=400, detail=error_detail)
            else:
                logging.info(f"{error_msg} for {session_id}")
                return False

        logging.info(
            f"Download button is available and enabled for {session_id}. Text: '{button_text}'"
        )
        return True

    except HTTPException:
        raise
    except Exception as e:
        error_msg = f"Download button validation error: {str(e)}"
        if raise_on_error:
            logging.error(f"{error_msg} for {session_id}")
            diagnostic_paths = await capture_error_screenshot(
                sessions, session_id, "download_button_error"
            )
            error_detail = f"Download button not available. Make sure a query has completed successfully first. Error: {str(e)}"
            if diagnostic_paths:
                error_detail = (
                    f"{error_detail} (screenshot: {diagnostic_paths.get('screenshot')})"
                )
            raise HTTPException(status_code=400, detail=error_detail)
        else:
            logging.warning(f"{error_msg} for {session_id}")
            return False


async def perform_xlsx_download(session_id: str, page: Page):
    """
    Perform the xlsx download by clicking the button (legacy method).

    This function is used for backwards compatibility with older frontend versions
    that don't support window.shortcutAutomation API.

    Args:
        session_id: The session ID
        page: The Playwright page object

    Returns:
        The download object from Playwright

    Raises:
        Exception if download fails
    """
    # Wait a moment to ensure download is ready
    await asyncio.sleep(1)

    # Set up download handling
    async with page.expect_download() as download_info:
        # Click the enabled download button
        @page_retry
        async def download_button_click():
            try:
                await page.click(
                    'button:has-text("Download Result"):not([disabled])',
                    force=False,
                )
                logging.info(f"Successfully clicked download button for {session_id}")
            except Exception as e:
                logging.error(f"Failed to click download button: {e}")
                raise

        await download_button_click()

    return await download_info.value


async def download_and_save_xlsx(
    session_id: str,
    page: Page,
    data_dir: str,
    sessions: Dict,
    validate_strict: bool = False,
) -> Optional[str]:
    """
    Download the current xlsx file and save it to the data directory.

    Automatically detects whether to use the new window.shortcutAutomation API
    or the legacy button-click method based on session capabilities.

    Args:
        session_id: The session ID
        page: The Playwright page object
        data_dir: The data directory path for this session
        sessions: The global sessions dictionary (for screenshot capture and capability detection)
        validate_strict: If True, raises HTTPException on errors.
                        If False, returns None silently on errors (lenient mode).

    Returns:
        Path to saved xlsx file if successful, None otherwise (when not strict)

    Raises:
        HTTPException: If validate_strict=True and download fails
    """
    try:
        # Check if automation API is available for this session
        has_automation_api = sessions[session_id].get("has_automation_api", False)

        if has_automation_api:
            # New way: use shortcutAutomation.download()
            logging.info(f"Using automation API for download (session {session_id})")
            file_bytes, file_name = await _download_file_from_automation_api(
                page, session_id
            )
        else:
            # Legacy way: validate button and click
            logging.info(
                f"Using legacy button click for download (session {session_id})"
            )
            if not await validate_download_button(
                page, session_id, sessions, raise_on_error=validate_strict
            ):
                return None

            download = await perform_xlsx_download(session_id, page)
            # Read download object to bytes
            download_path = await download.path()
            async with aiofiles.open(download_path, "rb") as f:
                file_bytes = await f.read()
            file_name = f"checkpoint_{session_id}.xlsx"

        # Common save logic for both methods
        os.makedirs(data_dir, exist_ok=True)

        # Save the file with timestamp
        timestamp = int(time.time())
        xlsx_path = os.path.join(data_dir, f"checkpoint_{timestamp}.xlsx")
        async with aiofiles.open(xlsx_path, "wb") as f:
            await f.write(file_bytes)

        logging.info(f"xlsx file saved to {xlsx_path}")
        return xlsx_path

    except HTTPException:
        # Re-raise HTTPException as-is (from strict validation)
        raise
    except Exception as e:
        error_msg = f"Failed to download/save xlsx for {session_id}: {e}"
        if validate_strict:
            logging.error(error_msg)
            diagnostic_paths = await capture_error_screenshot(
                sessions, session_id, "download_general_error"
            )
            error_detail = str(e)
            if diagnostic_paths:
                error_detail = (
                    f"{error_detail} (screenshot: {diagnostic_paths.get('screenshot')})"
                )
            raise HTTPException(status_code=500, detail=error_detail)
        else:
            logging.warning(error_msg)
            return None
