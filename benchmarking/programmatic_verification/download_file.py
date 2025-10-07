#!/usr/bin/env python3
"""
Download file utility for programmatic verification.
Downloads a file from a URL to a local temporary file.
"""

import logging
import os
import ssl
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

# Logger setup
logger = logging.getLogger(__name__)


def download_file(url: str, dest_path: Optional[str] = None) -> str:
    """
    Download a file from a URL to a local path.

    Args:
        url: URL to download the file from
        dest_path: Optional destination path. If not provided, creates a temporary file

    Returns:
        Path to the downloaded file

    Raises:
        Exception: If download fails
    """
    logger.info(f"Downloading file from URL: {url}")

    try:
        # Create SSL context for HTTPS requests
        ssl_context = ssl.create_default_context()

        # If no destination path provided, create a temporary file
        if dest_path is None:
            # Extract file extension from URL if possible
            url_path = urllib.parse.urlparse(url).path
            extension = Path(url_path).suffix if url_path else ".xlsx"

            # Create temporary file with appropriate extension
            fd, dest_path = tempfile.mkstemp(suffix=extension, prefix="download_")
            os.close(fd)  # Close the file descriptor
            logger.debug(f"Created temporary file: {dest_path}")

        # Download the file
        try:
            with urllib.request.urlopen(url, context=ssl_context) as response:
                with open(dest_path, "wb") as out_file:
                    # Read in chunks to handle large files
                    chunk_size = 8192
                    while True:
                        chunk = response.read(chunk_size)
                        if not chunk:
                            break
                        out_file.write(chunk)

            logger.info(f"Successfully downloaded file to: {dest_path}")
            return dest_path

        except urllib.error.HTTPError as e:
            logger.error(f"HTTP Error {e.code}: {e.reason}")
            # Clean up temp file if created
            if dest_path and os.path.exists(dest_path):
                os.remove(dest_path)
            raise Exception(f"Failed to download file: HTTP {e.code} - {e.reason}")

        except urllib.error.URLError as e:
            logger.error(f"URL Error: {e.reason}")
            # Clean up temp file if created
            if dest_path and os.path.exists(dest_path):
                os.remove(dest_path)
            raise Exception(f"Failed to download file: {e.reason}")

    except Exception as e:
        logger.error(f"Error downloading file: {e}")
        # Clean up temp file if created and error occurred
        if dest_path and os.path.exists(dest_path):
            try:
                os.remove(dest_path)
            except Exception:
                pass
        raise


def cleanup_download(file_path: str) -> None:
    """
    Clean up a downloaded file.

    Args:
        file_path: Path to the file to clean up
    """
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            logger.debug(f"Cleaned up downloaded file: {file_path}")
    except Exception as e:
        logger.warning(f"Error cleaning up file {file_path}: {e}")
