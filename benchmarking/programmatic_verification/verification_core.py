#!/usr/bin/env python3
"""
Core verification logic - pure functions with no side effects.
This module handles scoring only, no database or Ocean writes.
"""

from __future__ import annotations

import logging
from typing import Optional

from fundamental_ocean.models import VerificationType
from pydantic import BaseModel

from benchmarking.type.event import TaskDefinition

logger = logging.getLogger(__name__)


class ProgrammaticVerificationInput(BaseModel):
    """Input data for programmatic verification"""

    task_definition: TaskDefinition
    agent_output_path: str
    input_file_path: str
    golden_file_path: str
    work_dir: str
    generate_colored_output: bool = True
    task_metadata: Optional[dict] = None
    verification_type_override: Optional[str] = None  # Explicit verifier choice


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


def normalize_verification_type(verification_type: str) -> str:
    """
    Normalize verification type string to ensure consistent format.

    Args:
        verification_type: User-provided verification type (may be short form)

    Returns:
        Normalized verification type string
    """
    # Map short forms to full verification type names
    type_map = {
        "spreadsheet_benchmark": "spreadsheet_benchmark_verification",
        "spreadsheetbench": "spreadsheet_benchmark_verification",
        "accuracy": "accuracy_verification",
        "root_cause": "root_cause_verification",
        "placement": "placement_verification",
        "overwriting": "overwriting_verification",
        "hardcodes": "hardcodes_verification",
    }

    # If already in full form, return as-is
    if verification_type.endswith("_verification"):
        return verification_type

    # Otherwise, look up the short form
    return type_map.get(verification_type.lower(), verification_type)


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
