#!/usr/bin/env python3
"""
Verification models and utilities for the benchmarking service.
"""

from __future__ import annotations

import logging
from typing import Callable, Optional

from fundamental_ocean.models import VerificationType
from pydantic import BaseModel

from benchmarking.service.type.event import TaskDefinition

# Import verifiers from data directory
from data.src.core.verification.verifier_accuracy import verify_accuracy
from data.src.core.verification.verifier_hardcodes import verify as verify_hardcodes
from data.src.core.verification.verifier_overwriting import verify as verify_overwriting
from data.src.core.verification.verifier_placement import verify as verify_placement
from data.src.spreadsheetbench.verifier_spreadsheetbench import (
    verify_binary as verify_spreadsheetbench,
)

logger = logging.getLogger(__name__)


class VerificationResponse(BaseModel):
    """Result from programmatic verification - pure data, no side effects"""

    score: float  # Always 0-10 scale
    verification_type: (
        str
        | VerificationType  # e.g., "accuracy_verification", "spreadsheet_benchmark_verification"
    )
    annotated_output_path: Optional[str] = None
    details: Optional[str] = None  # AI-generated summary (if requested)
    details_share_link: Optional[str] = None
    success: bool = True
    error: Optional[str] = None


def determine_verification_type(tags: list[str]) -> VerificationType:
    """Determine the verification type based on the task tags"""
    if any("spreadsheet_benchmark" in tag for tag in tags):
        return VerificationType.SPREADSHEET_BENCHMARK
    elif any("root_cause" in tag for tag in tags):
        return VerificationType.ROOT_CAUSE
    elif any("placement" in tag for tag in tags):
        return VerificationType.PLACEMENT
    elif any("overwriting" in tag for tag in tags):
        return VerificationType.OVERWRITING
    elif any("hardcodes" in tag for tag in tags):
        return VerificationType.HARDCODING
    else:
        return VerificationType.ACCURACY


async def add_ai_summary_to_result(
    result: VerificationResponse,
    summarize_handle,
    task_definition: TaskDefinition,
    timeout: int = 900,
) -> VerificationResponse:
    """
    Generate AI summary for a verification result (expensive operation).
    This modifies the result in place and returns it.

    Args:
        result: The verification result to enhance
        summarize_handle: Async callable for summarization
        task_definition: Task definition for context
        timeout: Timeout in seconds for summary generation

    Returns:
        Updated result with details and share link
    """
    if not result.success or not result.annotated_output_path:
        logger.warning(
            "Cannot generate summary for failed verification or missing output"
        )
        return result

    try:
        logger.info("Generating AI summary for verification...")
        details, details_share_link = await summarize_handle(
            output_file=result.annotated_output_path,
            golden_file=task_definition.golden_file,
            task_definition=task_definition,
        )

        if details:
            result.details = details
            result.details_share_link = details_share_link
            logger.info(f"Generated summary: {len(details)} characters")

    except Exception as e:
        logger.error(f"Failed to generate AI summary: {e}")
        result.details = f"Summary generation failed: {str(e)}"

    return result


# Verifier registry mapping verification types to verifier functions
# Uses accuracy as fallback for ROOT_CAUSE until it's migrated to data directory
VERIFICATION_TYPE_TO_VERIFIER: dict[VerificationType, Callable] = {
    VerificationType.SPREADSHEET_BENCHMARK: verify_spreadsheetbench,
    VerificationType.ROOT_CAUSE: verify_accuracy,  # Fallback to accuracy
    VerificationType.PLACEMENT: verify_placement,
    VerificationType.OVERWRITING: verify_overwriting,
    VerificationType.HARDCODING: verify_hardcodes,
    VerificationType.ACCURACY: verify_accuracy,
}
