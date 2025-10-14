#!/usr/bin/env python3
"""
Pure signage verifier that checks if the sign (positive/negative) of values matches.

This verifier:
1. Identifies cells that differ between input and golden workbooks
2. For those cells, checks if the sign matches between golden and agent
3. Returns the raw count of sign mismatches (not a normalized score)

Unlike other verifiers that return a score between 0.0 and 1.0, this verifier
returns the absolute count of cells where the sign is incorrect.
"""

import logging
from typing import Tuple

import numpy as np
import pandas as pd
from benchmarking.programmatic_verification.verifier_utils.dataframe_utils import (
    align_multiple_dataframes,
    exceeds_tolerance,
    load_workbook_as_dataframes,
    to_numeric_array,
)

logger = logging.getLogger(__name__)


def check_sign_mismatch(
    golden_arr: np.ndarray,
    agent_arr: np.ndarray,
    diff_mask: np.ndarray,
) -> np.ndarray:
    """
    Check if signs differ between golden and agent arrays for cells in diff_mask.

    A sign mismatch occurs when:
    - Golden is positive and agent is negative (or zero)
    - Golden is negative and agent is positive (or zero)
    - Both are non-zero but have opposite signs

    Args:
        golden_arr: Numeric array from golden workbook
        agent_arr: Numeric array from agent workbook
        diff_mask: Boolean mask of cells that differ between input and golden

    Returns:
        Boolean mask where True indicates a sign mismatch
    """
    # Extract sign of each value: positive (>0) = True, negative/zero (<=0) = False
    golden_positive = golden_arr > 0
    agent_positive = agent_arr > 0

    # Sign mismatch occurs when signs differ
    # We only care about non-zero values
    golden_nonzero = np.abs(golden_arr) > 1e-10
    agent_nonzero = np.abs(agent_arr) > 1e-10

    # Both must be non-zero for sign comparison to be meaningful
    both_nonzero = golden_nonzero & agent_nonzero

    # Sign mismatch: both non-zero but different signs
    sign_mismatch = both_nonzero & (golden_positive != agent_positive)

    # Only consider cells that were in the original diff mask
    return diff_mask & sign_mismatch


def verify_sheet(
    sheet_name: str,
    input_df: pd.DataFrame | None,
    golden_df: pd.DataFrame,
    agent_df: pd.DataFrame | None,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Verify a single sheet by checking for sign mismatches.

    Args:
        sheet_name: Name of the sheet being verified
        input_df: Input DataFrame (None if sheet is missing)
        golden_df: Golden/expected DataFrame
        agent_df: Agent's output DataFrame (None if sheet is missing)

    Returns:
        Tuple of (diff_mask, sign_mismatch_mask) where:
        - diff_mask: Boolean mask of cells that differ between input and golden
        - sign_mismatch_mask: Boolean mask of cells with incorrect signs
    """
    # If input sheet is missing, treat as empty dataframe
    if input_df is None:
        input_df = pd.DataFrame()

    if agent_df is None:
        logger.warning(f"Sheet '{sheet_name}' missing in agent workbook")
        # Can't check signs if agent sheet is missing
        return np.array([[False]]), np.array([[False]])

    # Align all three dataframes to the same dimensions
    input_aligned, golden_aligned, agent_aligned = align_multiple_dataframes(
        input_df, golden_df, agent_df
    )

    # Convert to numeric arrays
    input_arr = to_numeric_array(input_aligned)
    golden_arr = to_numeric_array(golden_aligned)
    agent_arr = to_numeric_array(agent_aligned)

    # Find cells that differ between input and golden (the cells we care about)
    diff_mask = exceeds_tolerance(input_arr, golden_arr)

    if not diff_mask.any():
        # No differences in this sheet
        return diff_mask, np.zeros_like(diff_mask, dtype=bool)

    # Check for sign mismatches
    sign_mismatch_mask = check_sign_mismatch(golden_arr, agent_arr, diff_mask)

    return diff_mask, sign_mismatch_mask


def verify(
    input_path: str,
    golden_path: str,
    agent_path: str,
    task_metadata: dict | None = None,
    color_output: bool = False,
) -> int | None:
    """
    Pure signage verifier that returns raw count of sign mismatches.

    This verifier:
    1. Identifies cells that differ between input and golden workbooks
    2. For those cells, checks if the sign (positive/negative) matches between golden and agent
    3. Returns the raw count of cells with incorrect signs

    IMPORTANT: Unlike other verifiers that return a normalized score (0.0-1.0), this
    returns the absolute count of sign errors as an integer. When aggregating results:
    - The "total_score" is the sum of all sign errors across tasks
    - The "average_score" is the average number of sign errors per task
    - Lower values are better (fewer sign errors)

    Args:
        input_path: Path to input workbook
        golden_path: Path to golden/expected output workbook
        agent_path: Path to agent's output workbook
        task_metadata: Optional task metadata (unused by this verifier)
        color_output: Unused (for signature compatibility)

    Returns:
        Raw count of cells with sign mismatches, or None if task cannot be verified
        Lower count means better (fewer sign errors)
        None indicates no cells differ between input and golden
    """
    # Load all workbooks
    input_sheets = load_workbook_as_dataframes(input_path)
    golden_sheets = load_workbook_as_dataframes(golden_path)
    agent_sheets = load_workbook_as_dataframes(agent_path)

    total_sign_mismatches = 0
    total_diff_cells = 0

    # Process all sheets in golden workbook
    for sheet_name in golden_sheets.keys():
        input_df = input_sheets.get(sheet_name)
        golden_df = golden_sheets[sheet_name]
        agent_df = agent_sheets.get(sheet_name)

        # Verify the sheet
        diff_mask, sign_mismatch_mask = verify_sheet(
            sheet_name, input_df, golden_df, agent_df
        )

        # Count mismatches
        diff_cells = int(diff_mask.sum())
        sign_mismatch_cells = int(sign_mismatch_mask.sum())

        if diff_cells > 0:
            logger.debug(
                f"{sheet_name}: {diff_cells} diff cells, "
                f"{sign_mismatch_cells} sign mismatches"
            )

            total_diff_cells += diff_cells
            total_sign_mismatches += sign_mismatch_cells

    if total_diff_cells == 0:
        logger.warning(
            "No detected diffs between input and golden! Task cannot be verified."
        )
        return None

    logger.debug(
        f"Total: {total_diff_cells} diff cells, {total_sign_mismatches} sign mismatches"
    )

    return total_sign_mismatches


if __name__ == "__main__":
    import os

    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Example usage
    task_dir = "/path/to/tasks"
    run_dir = "/path/to/runs"
    task_id = "example_task"

    output = os.path.join(run_dir, f"{task_id}_run_1/output.xlsx")
    init = os.path.join(task_dir, f"{task_id}/initial.xlsx")
    golden = os.path.join(task_dir, f"{task_id}/golden.xlsx")

    mismatch_count = verify(
        input_path=init,
        golden_path=golden,
        agent_path=output,
    )

    logger.info(f"Sign mismatch count: {mismatch_count}")
