#!/usr/bin/env python3
"""
Core verification logic - pure functions with no side effects.
This module handles scoring only, no database or Ocean writes.
"""

import logging
import os
import shutil
from dataclasses import dataclass
from typing import Optional

from benchmarking.type.event import TaskDefinition

logger = logging.getLogger(__name__)


@dataclass
class ProgrammaticVerificationInput:
    """Input data for programmatic verification"""

    task_definition: TaskDefinition
    agent_output_path: str
    input_file_path: str
    golden_file_path: str
    work_dir: str
    generate_colored_output: bool = True
    task_metadata: Optional[dict] = None
    verification_type_override: Optional[str] = None  # Explicit verifier choice


@dataclass
class ProgrammaticVerificationResult:
    """Result from programmatic verification - pure data, no side effects"""

    score: float  # Always 0-10 scale
    verification_type: (
        str  # e.g., "accuracy_verification", "spreadsheet_benchmark_verification"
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


def determine_verification_type(tags: list[str]) -> str:
    """
    Determine which verifier to use based on task tags.

    Args:
        tags: List of task tags

    Returns:
        Verification type string
    """
    if any("spreadsheet_benchmark" in tag for tag in tags):
        return "spreadsheet_benchmark_verification"
    elif any("root_cause" in tag for tag in tags):
        return "root_cause_verification"
    elif any("placement" in tag for tag in tags):
        return "placement_verification"
    elif any("overwriting" in tag for tag in tags):
        return "overwriting_verification"
    elif any("hardcodes" in tag for tag in tags):
        return "hardcodes_verification"
    else:
        return "accuracy_verification"


def run_programmatic_verification(
    verification_input: ProgrammaticVerificationInput,
) -> ProgrammaticVerificationResult:
    """
    Run programmatic verification using the appropriate verifier.
    This is a pure function - it calculates scores but has no side effects.

    Args:
        verification_input: All input data needed for verification

    Returns:
        ProgrammaticVerificationResult with score and metadata
    """
    try:
        # Import verifiers
        from benchmarking.programmatic_verification.verifier_definitions.verifier_accuracy import (
            verify as verify_accuracy,
        )
        from benchmarking.programmatic_verification.verifier_definitions.verifier_spreadsheetbench import (
            verify as verify_spreadsheetbench,
        )

        task_def = verification_input.task_definition
        tags = task_def.tags or []

        # Determine verification type - use override if provided, otherwise use tags
        if verification_input.verification_type_override:
            verification_type = normalize_verification_type(
                verification_input.verification_type_override
            )
            logger.info(f"Using explicit verification type: {verification_type}")
        else:
            verification_type = determine_verification_type(tags)

        # Prepare work directory
        os.makedirs(verification_input.work_dir, exist_ok=True)

        # Copy agent output to work directory so verifier can create colored version
        work_agent_path = os.path.join(verification_input.work_dir, "output.xlsx")

        # Only copy if source and destination are different files
        if not os.path.exists(work_agent_path) or not os.path.samefile(
            verification_input.agent_output_path, work_agent_path
        ):
            shutil.copyfile(verification_input.agent_output_path, work_agent_path)

        logger.info(f"Running {verification_type} for task {task_def.original_task_id}")

        # Run the appropriate verifier
        score: float | None = None

        if verification_type == "spreadsheet_benchmark_verification":
            # Try to get task metadata if available
            task_metadata = verification_input.task_metadata
            if not task_metadata:
                try:
                    from benchmarking.programmatic_verification.tests.verify_benchmark_run import (
                        get_task_metadata,
                    )

                    cleaned_task_id = task_def.original_task_id.replace(
                        "spreadsheet_bench_", ""
                    )
                    task_metadata = get_task_metadata(cleaned_task_id)
                    logger.info(f"Retrieved metadata for {cleaned_task_id}")
                except Exception as e:
                    logger.warning(
                        f"Could not retrieve task metadata for {task_def.original_task_id}: {e}"
                    )
                    task_metadata = None

            score = verify_spreadsheetbench(
                input_path=verification_input.input_file_path,
                golden_path=verification_input.golden_file_path,
                agent_path=work_agent_path,
                task_metadata=task_metadata,
                color_output=verification_input.generate_colored_output,
            )

        else:
            # Use accuracy verifier for all other types
            score = verify_accuracy(
                input_path=verification_input.input_file_path,
                golden_path=verification_input.golden_file_path,
                agent_path=work_agent_path,
                task_metadata=verification_input.task_metadata,
                color_output=verification_input.generate_colored_output,
            )

        # Handle None score (task cannot be verified)
        if score is None:
            logger.warning(
                f"Verifier returned None for task {task_def.original_task_id} when the agent output file is identical to the initial file"
            )
            return ProgrammaticVerificationResult(
                score=-1.0,
                verification_type=verification_type,
                success=False,
                error="Task cannot be verified when the agent output file is identical to the initial file",
            )

        # Convert score to 0-10 scale (verifiers return 0-1)
        score_0_to_10 = score * 10.0

        # Find the annotated output file
        annotated_output_path = None
        if verification_input.generate_colored_output:
            if verification_type == "spreadsheet_benchmark_verification":
                colored_filename = "output_colored_spreadsheetbench.xlsx"
            else:
                colored_filename = "output_colored_accuracy.xlsx"

            annotated_output_path = os.path.join(
                verification_input.work_dir, colored_filename
            )
            if not os.path.exists(annotated_output_path):
                logger.warning(
                    f"Expected annotated output at {annotated_output_path} but not found"
                )
                annotated_output_path = None

        logger.info(
            f"Verification complete: score={score_0_to_10:.2f}, type={verification_type}"
        )

        return ProgrammaticVerificationResult(
            score=score_0_to_10,
            verification_type=verification_type,
            annotated_output_path=annotated_output_path,
            success=True,
        )

    except Exception as e:
        logger.error(f"Verification failed: {e}", exc_info=True)
        return ProgrammaticVerificationResult(
            score=-1.0,
            verification_type="error",
            success=False,
            error=str(e),
        )


async def add_ai_summary_to_result(
    result: ProgrammaticVerificationResult,
    summarize_handle,
    task_definition: TaskDefinition,
    timeout: int = 900,
) -> ProgrammaticVerificationResult:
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
