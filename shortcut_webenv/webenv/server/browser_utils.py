# NOTE: this was originally copied from benchmarking/runners/browser_utils.py
# and then modified to fit the needs of the webenv.

import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Callable, List
from urllib.parse import urlparse

import httpx
from playwright.async_api import Page
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)


class FileDownloadError(Exception):
    """
    Exception for non-retriable file download errors (e.g., 404, 403).
    These should not be retried as they indicate client errors.
    """

    def __init__(self, message: str, status_code: int = None, url: str = None):
        super().__init__(message)
        self.status_code = status_code
        self.url = url


def page_retry(func: Callable) -> Callable:
    """
    Decorator for retry logic with smart error handling.

    Retries on transient errors (network issues, 5xx server errors) but NOT on:
    - FileDownloadError (4xx client errors like 404, 403)
    - Other non-retriable errors

    Max 3 attempts with exponential backoff (4-15 seconds between attempts).
    """

    def should_retry(retry_state):
        """Custom retry predicate that excludes FileDownloadError."""
        if retry_state.outcome.failed:
            exception = retry_state.outcome.exception()
            # Don't retry FileDownloadError (client errors)
            if isinstance(exception, FileDownloadError):
                return False
            # Retry all other exceptions
            return True
        return False

    return retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=15),
        after=lambda retry_state: logging.info(
            f"#{retry_state.attempt_number} retrying {retry_state.fn.__name__} "
            f"after {retry_state.seconds_since_start:.2f} seconds"
        ),
        retry=should_retry,
        reraise=True,  # Re-raise the original exception instead of RetryError
    )(func)


@page_retry
async def wait_for_loading(page: Page):
    await page.wait_for_selector("text=Loading...", state="hidden", timeout=5000)


async def build_browser_context(video_dir: str | None = None):
    window_size = {"width": 1920, "height": 1080}
    context = {
        "viewport": window_size,
        "user_agent": "Shortcut Runner",
        "accept_downloads": True,
    }
    if video_dir:
        context["record_video_dir"] = video_dir
        context["record_video_size"] = window_size
    return context


def get_domain(url: str) -> str:
    return url.split("//")[1].split("/")[0]


@page_retry
async def upload_supplementary_files(page: Page, supplementary_file_paths: List[str]):
    try:
        async with page.expect_file_chooser() as fc_info:
            await page.locator("text=Attach Files").click()
            file_chooser = await fc_info.value
            await file_chooser.set_files(supplementary_file_paths)
    except Exception as e:
        print(f"Error uploading supplementary files: {e}")
        raise e


async def _download_file_from_url(url: str) -> str:
    """
    Download a file from URL to a temporary location and return the local path.

    Raises:
        FileDownloadError: For 4xx client errors (non-retriable)
        httpx.HTTPStatusError: For 5xx server errors (retriable)
        httpx.TimeoutException: For timeouts (retriable)
    """
    # Create a temporary file with the same extension as the URL
    parsed_url = urlparse(url)
    filename = Path(parsed_url.path).name
    ext = Path(filename).suffix or ".tmp"

    # Create temp file
    temp_fd, temp_path = tempfile.mkstemp(suffix=ext)
    os.close(temp_fd)  # Close the file descriptor, we'll write to it with httpx

    logging.info(f"Downloading {url} to {temp_path}")

    try:
        async with httpx.AsyncClient(timeout=300.0) as client:
            response = await client.get(url)
            response.raise_for_status()

            # Write the downloaded content to the temp file
            with open(temp_path, "wb") as f:
                f.write(response.content)

        logging.info(f"Downloaded {len(response.content)} bytes to {temp_path}")
        return temp_path

    except httpx.HTTPStatusError as e:
        # Classify error: 4xx = client error (don't retry), 5xx = server error (retry)
        status_code = e.response.status_code
        if 400 <= status_code < 500:
            # Client errors (404, 403, etc.) should not be retried
            error_msg = (
                f"File not accessible at {url}: "
                f"HTTP {status_code} {e.response.reason_phrase}"
            )
            logging.error(error_msg)
            # Clean up temp file
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise FileDownloadError(error_msg, status_code=status_code, url=url) from e
        else:
            # Server errors (5xx) should be retried
            logging.warning(f"Server error {status_code} downloading {url}, will retry")
            # Clean up temp file
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise  # Re-raise for retry logic

    except Exception as e:
        # Clean up temp file on any error
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def _is_url(input_file: str) -> bool:
    """Check if the input is a URL (http/https) or a local file path"""
    return input_file.startswith("http://") or input_file.startswith("https://")


def _normalize_file_uri(input_file: str) -> str:
    """Convert file:// URI to local path"""
    if input_file.startswith("file://"):
        # Remove file:// prefix and return the path
        return input_file[7:]  # len("file://") = 7
    return input_file


@page_retry
async def file_upload(page: Page, input_file: str, data_dir: str = None):
    """Upload a file from either a local path, file:// URI, or http(s) URL

    Args:
        page: The Playwright page object
        input_file: The input file URI (local path, file://, or http(s) URL)
        data_dir: Optional directory to save a copy of the input file
    """
    local_file_path = input_file
    temp_file_path = None

    try:
        # Check if it's a URL that needs to be downloaded
        if _is_url(input_file):
            logging.info(f"Detected URL, downloading: {input_file}")
            temp_file_path = await _download_file_from_url(input_file)
            local_file_path = temp_file_path
        else:
            # Normalize file:// URIs to local paths
            local_file_path = _normalize_file_uri(input_file)
            logging.info(f"Using local file: {local_file_path}")

        # Now upload the local file
        async with page.expect_file_chooser() as fc_info:
            await page.locator("#inputFile").click()
            file_chooser = await fc_info.value
            await file_chooser.set_files(local_file_path)

        logging.info(f"File uploaded successfully: {local_file_path}")

        # Save a copy to the data directory if provided
        if data_dir and os.path.exists(local_file_path):
            try:
                os.makedirs(data_dir, exist_ok=True)

                # Get the file extension from the local file
                file_ext = Path(local_file_path).suffix or ".bin"
                saved_file_path = os.path.join(data_dir, f"input_file{file_ext}")

                # Copy the file to the data directory
                shutil.copy2(local_file_path, saved_file_path)
                logging.info(f"Saved copy of input file to {saved_file_path}")
            except Exception as save_error:
                logging.warning(f"Failed to save input file copy: {save_error}")

    except Exception as e:
        logging.error(f"Error uploading input file: {e}")
        raise e
    finally:
        # Clean up temporary file if we created one
        if temp_file_path and os.path.exists(temp_file_path):
            try:
                os.remove(temp_file_path)
                logging.info(f"Cleaned up temporary file: {temp_file_path}")
            except Exception as cleanup_error:
                logging.warning(
                    f"Failed to clean up temp file {temp_file_path}: {cleanup_error}"
                )


async def upload_file_with_automation_api(page: Page, file_url: str) -> dict:
    """
    Upload file using window.shortcutAutomation.loadFile() API.

    This is the new method that requires frontend support for window.shortcutAutomation.
    For backwards compatibility with older frontends, use file_upload() instead.

    Args:
        page: The Playwright page object
        file_url: The URL of the file to upload

    Returns:
        dict: Result from the API containing success status, fileId, and conversationId

    Raises:
        Exception: If upload fails with error details from the API
    """
    logging.info(f"Uploading file via automation API: {file_url}")

    result = await page.evaluate(
        """
        async (url) => {
            return await window.shortcutAutomation.loadFile(url);
        }
        """,
        file_url,
    )

    if not result.get("success"):
        error_msg = result.get("error", "Unknown error during file upload")
        logging.error(f"File upload failed via automation API: {error_msg}")
        raise Exception(f"Failed to upload file: {error_msg}")

    logging.info(
        f"File uploaded successfully via automation API. File ID: {result.get('fileId')}, Conversation ID: {result.get('conversationId')}"
    )
    return result


@page_retry
async def enter_user_query(page: Page, user_query: str):
    logging.info(f"Original query: {user_query}")
    await page.fill("#userQuery", user_query)
