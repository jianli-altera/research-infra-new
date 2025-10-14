#!/usr/bin/env python3
"""
Placement verifier using pandas with calamine engine.

This verifier detects cells that were incorrectly placed by the agent.
It focuses on cells that:
1. Are empty/NaN in golden (should remain empty)
2. Are not empty/NaN in the agent output (incorrectly placed content)

Score = 1 - (misplaced_cells / total_diff_cells)
"""

import logging
import os
from typing import Tuple

import numpy as np
import pandas as pd
from benchmarking.programmatic_verification.verifier_utils.dataframe_utils import (
    align_multiple_dataframes,
    exceeds_tolerance,
    load_workbook_as_dataframes,
    to_numeric_array,
)
from benchmarking.programmatic_verification.verifier_utils.openpyxl_utils import (
    apply_coloring,
)

logger = logging.getLogger(__name__)


def find_misplaced_cells(
    input_df: pd.DataFrame,
    golden_df: pd.DataFrame,
    agent_df: pd.DataFrame,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Find cells that were incorrectly placed by the agent.

    Args:
        input_df: Input DataFrame
        golden_df: Golden DataFrame
        agent_df: Agent's output DataFrame

    Returns:
        Tuple of (diff_mask, misplaced_mask) where:
        - diff_mask: Boolean mask of cells that differ between input and golden
        - misplaced_mask: Boolean mask of cells that were incorrectly placed
    """
    # Align all three dataframes to the same dimensions
    input_aligned, golden_aligned, agent_aligned = align_multiple_dataframes(
        input_df, golden_df, agent_df
    )

    # Find empty cells in golden (should remain empty)
    golden_empty_mask = golden_aligned.isna()

    # Find non-empty cells in agent (has content)
    agent_non_empty_mask = agent_aligned.notna()

    # Convert to numeric arrays for numeric comparison
    input_arr = to_numeric_array(input_aligned)
    golden_arr = to_numeric_array(golden_aligned)

    # Find cells that differ between input and golden (cells that should change)
    # Check both numeric differences AND string differences
    numeric_diff_mask = exceeds_tolerance(input_arr, golden_arr)
    string_diff_mask = (input_aligned.astype(str) != golden_aligned.astype(str)).values
    diff_mask = np.logical_or(numeric_diff_mask, string_diff_mask)

    # Misplaced cells are:
    # 1. Empty in golden (should remain empty)
    # 2. Not empty in agent (has content placed there)
    misplaced_mask = np.logical_and(
        golden_empty_mask.values, agent_non_empty_mask.values
    )

    return diff_mask, misplaced_mask


def verify_sheet(
    sheet_name: str,
    input_df: pd.DataFrame | None,
    golden_df: pd.DataFrame,
    agent_df: pd.DataFrame | None,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Verify a single sheet for placement errors.

    Args:
        sheet_name: Name of the sheet being verified
        input_df: Input DataFrame (None if sheet is missing)
        golden_df: Golden/expected DataFrame
        agent_df: Agent's output DataFrame (None if sheet is missing)

    Returns:
        Tuple of (diff_mask, misplaced_mask) where:
        - diff_mask: Boolean mask of cells that differ between input and golden
        - misplaced_mask: Boolean mask of cells that were incorrectly placed
    """
    # If input sheet is missing, treat as empty dataframe
    if input_df is None:
        input_df = pd.DataFrame()

    if agent_df is None:
        # Sheet missing in agent workbook - no misplacements possible
        logger.warning(f"Sheet '{sheet_name}' missing in agent workbook")
        # Still compute diff_mask for context
        input_aligned, golden_aligned = align_multiple_dataframes(input_df, golden_df)
        input_arr = to_numeric_array(input_aligned)
        golden_arr = to_numeric_array(golden_aligned)
        # Check both numeric differences AND string differences
        numeric_diff_mask = exceeds_tolerance(input_arr, golden_arr)
        string_diff_mask = (
            input_aligned.astype(str) != golden_aligned.astype(str)
        ).values
        diff_mask = np.logical_or(numeric_diff_mask, string_diff_mask)
        return diff_mask, np.zeros_like(diff_mask, dtype=bool)

    # Find misplaced cells
    diff_mask, misplaced_mask = find_misplaced_cells(input_df, golden_df, agent_df)

    return diff_mask, misplaced_mask


def verify(
    input_path: str,
    golden_path: str,
    agent_path: str,
    task_metadata: dict | None = None,
    color_output: bool = False,
) -> float | None:
    """
    Verifier that detects cells incorrectly placed by the agent.

    This verifier:
    1. Loads workbooks using pandas with calamine engine
    2. Identifies cells that differ between input and golden (expected changes)
    3. Identifies cells that are empty in golden but non-empty in agent
    4. Calculates score as: 1 - (misplaced_cells / total_diff_cells)

    Args:
        input_path: Path to input workbook
        golden_path: Path to golden/expected output workbook
        agent_path: Path to agent's output workbook
        task_metadata: Optional task metadata (unused by this verifier, for signature compatibility)
        color_output: If True, save a colored version as 'output_colored_placement.xlsx'
                     Green borders = expected diff cells, Red highlight = misplaced cells

    Returns:
        Score as a float between 0.0 and 1.0, or None if task cannot be verified
        Higher score means fewer misplacements (better)
        None indicates no cells differ between input and golden
    """
    # Load all workbooks
    input_sheets = load_workbook_as_dataframes(input_path)
    golden_sheets = load_workbook_as_dataframes(golden_path)
    agent_sheets = load_workbook_as_dataframes(agent_path)

    total_diff_cells = 0
    total_misplacements = 0
    diff_masks = {}  # Store diff masks for coloring
    misplaced_masks = {}  # Store misplaced masks for coloring

    # Process all sheets in golden workbook
    for sheet_name in golden_sheets.keys():
        input_df = input_sheets.get(sheet_name)
        golden_df = golden_sheets[sheet_name]
        agent_df = agent_sheets.get(sheet_name)

        # Verify the sheet
        diff_mask, misplaced_mask = verify_sheet(
            sheet_name, input_df, golden_df, agent_df
        )

        # Calculate metrics from masks
        diff_cells = int(diff_mask.sum())
        if diff_cells > 0:
            misplaced_cells = int(misplaced_mask.sum())

            logger.debug(
                f"{sheet_name}: {diff_cells} diffs, {misplaced_cells} misplacements"
            )

            total_diff_cells += diff_cells
            total_misplacements += misplaced_cells

            # Store masks for coloring
            diff_masks[sheet_name] = diff_mask
            misplaced_masks[sheet_name] = misplaced_mask

    if total_diff_cells == 0:
        logger.warning(
            "No detected diffs between input and golden! Task cannot be verified."
        )
        return None

    # Score: 1 - (misplacements / total_diffs)
    # Higher score = fewer misplacements = better
    score = 1.0 - (total_misplacements / total_diff_cells)
    logger.debug(
        f"{total_diff_cells} diff cells, {total_misplacements} misplacements, score: {score:.3f}"
    )

    # Apply coloring if requested
    if color_output:
        # Save in same directory as agent output with name 'output_colored_placement.xlsx'
        output_dir = os.path.dirname(agent_path)
        colored_path = os.path.join(output_dir, "output_colored_placement.xlsx")
        apply_coloring(agent_path, colored_path, misplaced_masks, misplaced_masks)

    return max(score, 0.0)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    task_dir = "/Users/alteratest/Desktop/BENCHMARKS/all_tasks"
    run_dir = "/Users/alteratest/Desktop/BENCHMARKS/benchmark_20250927_003502_b568e48e"
    id = "Simple_AccDil_Classroom"

    output = os.path.join(run_dir, f"{id}_run_1/output.xlsx")
    init = os.path.join(task_dir, f"{id}/initial.xlsx")
    golden = os.path.join(task_dir, f"{id}/golden.xlsx")

    score = verify(
        input_path=init,
        golden_path=golden,
        agent_path=output,
        color_output=True,
    )

    logger.info(f"Score: {score}")
