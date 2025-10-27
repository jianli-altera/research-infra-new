"""Verification operations for SpreadsheetEnv."""

from pathlib import Path
from typing import Optional, Union

from sheet_env_sdk.models import VerificationResponse


class VerificationMixin:
    """Mixin providing verification methods."""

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
            task_id: Task identifier
            file_bytes: File bytes to verify
            benchmark_id: Optional benchmark ID for tracking
            summarize: Whether to generate AI summary (expensive)
            annotate_file_path: Optional path to save annotated file

        Returns:
            VerificationResponse with score, success, verification_type, and optional error
        """
        return await self.verification_client.verify_with_bytes(
            task_id=task_id,
            file_bytes=file_bytes,
            benchmark_id=benchmark_id,
            summarize=summarize,
            annotate_file_path=annotate_file_path,
        )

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
            task_id: Task identifier
            file_path: Path to output file to verify
            benchmark_id: Optional benchmark ID for tracking
            summarize: Whether to generate AI summary
            annotate_file_path: Optional path to save annotated file

        Returns:
            VerificationResponse with score, success, verification_type, and optional error
        """
        return await self.verification_client.verify_with_file(
            task_id=task_id,
            file_path=file_path,
            benchmark_id=benchmark_id,
            summarize=summarize,
            annotate_file_path=annotate_file_path,
        )
