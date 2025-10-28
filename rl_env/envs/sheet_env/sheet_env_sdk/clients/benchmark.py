"""Client for benchmark service operations."""

import logging
import os
import tempfile
from pathlib import Path
from typing import Optional

import httpx

from sheet_env_sdk import constants
from sheet_env_sdk.clients.base import BaseHTTPClient
from sheet_env_sdk.exceptions import NetworkError
from sheet_env_sdk.models import TaskDefinition

logger = logging.getLogger(__name__)


class BenchmarkClient(BaseHTTPClient):
    """Client for benchmark service operations."""

    def get_file_url(self, file_path: str) -> str:
        """Get the full URL for a file from the benchmark service.

        Args:
            file_path: Relative file path

        Returns:
            Full URL to the file
        """
        # Strip leading slash if present
        clean_path = file_path.lstrip("/")
        return f"{self.base_url}/files/{clean_path}"

    async def get_task_definition(self, task_id: str) -> TaskDefinition:
        """Get task definition from benchmark service.

        Args:
            task_id: Task identifier

        Returns:
            TaskDefinition with user_query, file_uploads, and initial_file

        Raises:
            NetworkError: If task not found or request fails
        """
        logger.info(f"Fetching task definition for {task_id}")

        try:
            response = await self._get(f"tests/{task_id}")
            data = response.json()

            # Validate and parse response into TaskDefinition
            task_def = TaskDefinition(
                user_query=data["user_query"],
                file_uploads=data.get("file_uploads", []),
                initial_file=data["initial_file"],
            )

            logger.info(f"Successfully fetched task {task_id}")
            return task_def

        except KeyError as e:
            # Missing required field in response
            logger.error(f"Invalid task response for {task_id}: missing field {e}")
            raise NetworkError(f"Invalid task definition for {task_id}: missing field {e}") from e

        except Exception as e:
            logger.error(f"Failed to get task definition for {task_id}: {e}")
            raise

    def download_file(self, file_path: str, dest_path: Optional[str] = None) -> str:
        """Download a file from the benchmark service.

        Args:
            file_path: Relative file path on the benchmark service
            dest_path: Optional destination path. If not provided, creates a temporary file

        Returns:
            Path to the downloaded file

        Raises:
            NetworkError: If download fails due to HTTP or network errors
        """
        url = self.get_file_url(file_path)
        logger.info(f"Downloading file from URL: {url}")

        temp_file_created = dest_path is None

        try:
            # If no destination path provided, create a temporary file
            if dest_path is None:
                # Extract file extension from file path
                extension = Path(file_path).suffix if file_path else constants.FILE_EXTENSION_XLSX

                # Create temporary file with appropriate extension
                fd, dest_path = tempfile.mkstemp(suffix=extension, prefix="download_")
                os.close(fd)  # Close the file descriptor
                logger.debug(f"Created temporary file: {dest_path}")

            # Download the file using httpx
            try:
                with httpx.Client(timeout=constants.DEFAULT_DOWNLOAD_TIMEOUT) as client:
                    response = client.get(url)
                    response.raise_for_status()

                    with open(dest_path, "wb") as out_file:
                        out_file.write(response.content)

                logger.info(f"Successfully downloaded file to: {dest_path}")
                return dest_path

            except httpx.HTTPStatusError as e:
                logger.error(f"HTTP Error {e.response.status_code}: {e.response.reason_phrase}")
                # Clean up temp file if we created it
                if temp_file_created and dest_path and os.path.exists(dest_path):
                    os.remove(dest_path)
                raise NetworkError(
                    f"Failed to download file from {url}: "
                    f"HTTP {e.response.status_code} - {e.response.reason_phrase}"
                ) from e

            except httpx.TimeoutException as e:
                logger.error(f"Timeout downloading file: {e}")
                # Clean up temp file if we created it
                if temp_file_created and dest_path and os.path.exists(dest_path):
                    os.remove(dest_path)
                raise NetworkError(f"Timeout downloading file from {url}") from e

            except httpx.RequestError as e:
                logger.error(f"Request Error: {e}")
                # Clean up temp file if we created it
                if temp_file_created and dest_path and os.path.exists(dest_path):
                    os.remove(dest_path)
                raise NetworkError(f"Failed to download file from {url}: {e}") from e

        except NetworkError:
            # Re-raise NetworkError as-is
            raise
        except Exception as e:
            logger.error(f"Unexpected error downloading file: {e}")
            # Clean up temp file if we created it and error occurred
            if temp_file_created and dest_path and os.path.exists(dest_path):
                try:
                    os.remove(dest_path)
                except Exception:
                    pass
            raise NetworkError(f"Unexpected error downloading file from {url}: {e}") from e
