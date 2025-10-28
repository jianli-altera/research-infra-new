"""Client for programmatic verification service."""

import base64
import io
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Union

import aiofiles

from sheet_env_sdk import constants
from sheet_env_sdk.clients.base import BaseHTTPClient
from sheet_env_sdk.exceptions import VerificationError
from sheet_env_sdk.models import VerificationResponse

logger = logging.getLogger(__name__)


class VerificationClient(BaseHTTPClient):
    """Client for programmatic verification service.

    Handles:
    - Verifying output files against golden files
    - Supporting both file paths and byte content
    """

    async def verify_with_bytes(
        self,
        task_id: str,
        file_bytes: bytes,
        benchmark_id: Optional[str] = None,
        summarize: bool = False,
        annotate_file_path: Optional[Union[str, Path]] = None,
    ) -> VerificationResponse:
        """Verify output file bytes against task's golden file.

        Args:
            task_id: Task identifier to verify against
            file_bytes: Output file bytes to verify
            benchmark_id: Optional benchmark ID for tracking
            summarize: Whether to generate AI summary (expensive, slower)
            annotate_file_path: Optional path to save annotated file

        Returns:
            VerificationResponse with score, success, verification_type, and optional error

        Raises:
            VerificationError: If verification service fails
        """
        logger.info(f"Verifying task {task_id} with provided bytes ({len(file_bytes)} bytes)")

        try:
            # Prepare multipart form data
            files = {
                "output_file": (
                    constants.DEFAULT_OUTPUT_FILENAME,
                    io.BytesIO(file_bytes),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            }

            data = {
                "task_id": task_id,
                "summarize": str(summarize).lower(),
            }

            if benchmark_id:
                data["benchmark_id"] = benchmark_id

            # Call verification API
            response = await self._post(
                "learning/verify-with-file",
                files=files,
                data=data,
            )

            result = response.json()

            # Save annotated file if path provided
            if annotate_file_path and "annotated_file" in result:
                await self._save_annotated_file(
                    result["annotated_file"],
                    annotate_file_path,
                )

            logger.info(
                f"Verification complete for {task_id}: "
                f"success={result.get('success')}, score={result.get('score')}"
            )

            return VerificationResponse(**result)

        except Exception as e:
            logger.error(f"Verification failed for {task_id}: {e}")
            raise VerificationError(
                f"Failed to verify task {task_id}: {str(e)}"
            ) from e

    async def verify_with_file(
        self,
        task_id: str,
        file_path: Union[str, Path],
        benchmark_id: Optional[str] = None,
        summarize: bool = False,
        annotate_file_path: Optional[Union[str, Path]] = None,
    ) -> VerificationResponse:
        """Verify output file against task's golden file.

        Args:
            task_id: Task identifier to verify against
            file_path: Path to agent output file to verify
            benchmark_id: Optional benchmark ID for tracking
            summarize: Whether to generate AI summary (expensive, slower)
            annotate_file_path: Optional path to save annotated file

        Returns:
            VerificationResponse with score, success, verification_type, and optional error

        Raises:
            FileNotFoundError: If file_path doesn't exist
            VerificationError: If verification service fails
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        logger.info(f"Verifying task {task_id} with file {file_path}")

        # Read file asynchronously
        async with aiofiles.open(file_path, "rb") as f:
            file_bytes = await f.read()

        # Delegate to verify_with_bytes
        return await self.verify_with_bytes(
            task_id=task_id,
            file_bytes=file_bytes,
            benchmark_id=benchmark_id,
            summarize=summarize,
            annotate_file_path=annotate_file_path,
        )

    async def _save_annotated_file(
        self,
        annotated_file_data: Dict[str, Any],
        save_path: Union[str, Path],
    ) -> None:
        """Save base64-encoded annotated file asynchronously.

        Args:
            annotated_file_data: Dict with 'content_base64' and 'size_bytes'
            save_path: Path to save the file

        Raises:
            VerificationError: If saving fails
        """
        try:
            content_base64 = annotated_file_data["content_base64"]
            content_bytes = base64.b64decode(content_base64)

            save_path = Path(save_path)
            save_path.parent.mkdir(parents=True, exist_ok=True)

            async with aiofiles.open(save_path, "wb") as f:
                await f.write(content_bytes)

            logger.info(
                f"Saved annotated file ({annotated_file_data.get('size_bytes', 0)} bytes) "
                f"to {save_path}"
            )

        except Exception as e:
            logger.error(f"Failed to save annotated file to {save_path}: {e}")
            raise VerificationError(
                f"Failed to save annotated file: {str(e)}"
            ) from e
