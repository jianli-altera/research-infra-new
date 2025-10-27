"""Client for benchmark service operations."""

import logging
from typing import Optional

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
            raise NetworkError(
                f"Invalid task definition for {task_id}: missing field {e}"
            ) from e

        except Exception as e:
            logger.error(f"Failed to get task definition for {task_id}: {e}")
            raise
