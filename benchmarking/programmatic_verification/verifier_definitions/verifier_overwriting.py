#!/usr/bin/env python3
"""
Overwriting verifier using pandas with calamine engine.

This verifier detects cells that were incorrectly modified by the agent.
It focuses on cells that:
1. Are the same between input and golden (shouldn't be changed)
2. Are not empty in the input
3. Were modified by the agent anyway (overwriting error)

Score = 1 - (overwritten_cells / total_diff_cells)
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


def find_overwritten_cells(
    input_df: pd.DataFrame,
    golden_df: pd.DataFrame,
    agent_df: pd.DataFrame,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Find cells that were incorrectly overwritten by the agent.

    Args:
        input_df: Input DataFrame
        golden_df: Golden DataFrame
        agent_df: Agent's output DataFrame

    Returns:
        Tuple of (diff_mask, overwrite_mask) where:
        - diff_mask: Boolean mask of cells that differ between input and golden
        - overwrite_mask: Boolean mask of cells that were incorrectly overwritten
    """
    # Align all three dataframes to the same dimensions
    input_aligned, golden_aligned, agent_aligned = align_multiple_dataframes(
        input_df, golden_df, agent_df
    )

    # Find non-empty cells in input BEFORE numeric conversion
    # Check for both non-null and non-empty string values
    non_empty_mask = input_aligned.notna()

    # Convert to numeric arrays for numeric comparison
    input_arr = to_numeric_array(input_aligned)
    golden_arr = to_numeric_array(golden_aligned)
    agent_arr = to_numeric_array(agent_aligned)

    # Find cells that differ between input and golden (cells that should change)
    # Check both numeric differences AND string differences
    numeric_diff_mask = exceeds_tolerance(input_arr, golden_arr)
    string_diff_mask = (input_aligned.astype(str) != golden_aligned.astype(str)).values
    diff_mask = np.logical_or(numeric_diff_mask, string_diff_mask)

    # Find cells where agent differs from input
    # Check both numeric differences AND string differences
    numeric_agent_diff = exceeds_tolerance(input_arr, agent_arr)
    string_agent_diff = (input_aligned.astype(str) != agent_aligned.astype(str)).values
    agent_differs_from_input = np.logical_or(numeric_agent_diff, string_agent_diff)

    # Find cells that are the same between input and golden (shouldn't change) and not empty in input
    same_mask = np.logical_and(~diff_mask, non_empty_mask.values)

    # Overwritten cells are:
    # 1. Same between input and golden (shouldn't change)
    # 2. Not empty in input (has content, including strings)
    # 3. Agent modified them anyway (differs from input)
    overwrite_mask = np.logical_and(same_mask, agent_differs_from_input)
    return same_mask, overwrite_mask


def verify_sheet(
    sheet_name: str,
    input_df: pd.DataFrame | None,
    golden_df: pd.DataFrame,
    agent_df: pd.DataFrame | None,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Verify a single sheet for overwriting errors.

    Args:
        sheet_name: Name of the sheet being verified
        input_df: Input DataFrame (None if sheet is missing)
        golden_df: Golden/expected DataFrame
        agent_df: Agent's output DataFrame (None if sheet is missing)

    Returns:
        Tuple of (diff_mask, overwrite_mask) where:
        - diff_mask: Boolean mask of cells that differ between input and golden
        - overwrite_mask: Boolean mask of cells that were incorrectly overwritten
    """
    # If input sheet is missing, treat as empty dataframe
    if input_df is None:
        input_df = pd.DataFrame()

    if agent_df is None:
        # Sheet missing in agent workbook - no overwrites possible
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
        same_mask = ~diff_mask

        return same_mask, np.zeros_like(same_mask, dtype=bool)

    # Find overwritten cells
    same_mask, overwrite_mask = find_overwritten_cells(input_df, golden_df, agent_df)

    return same_mask, overwrite_mask


def verify(
    input_path: str,
    golden_path: str,
    agent_path: str,
    task_metadata: dict | None = None,
    color_output: bool = False,
) -> float | None:
    """
    Verifier that detects cells incorrectly overwritten by the agent.

    This verifier:
    1. Loads workbooks using pandas with calamine engine
    2. Identifies cells that differ between input and golden (expected changes)
    3. Identifies cells that are the same between input and golden but non-empty
    4. Checks which of those cells were modified by the agent (overwriting errors)
    5. Calculates score as: 1 - (overwritten_cells / total_diff_cells)

    Args:
        input_path: Path to input workbook
        golden_path: Path to golden/expected output workbook
        agent_path: Path to agent's output workbook
        task_metadata: Optional task metadata (unused by this verifier, for signature compatibility)
        color_output: If True, save a colored version as 'output_colored_overwriting.xlsx'
                     Green borders = expected diff cells, Yellow highlight = overwritten cells

    Returns:
        Score as a float between 0.0 and 1.0, or None if task cannot be verified
        Higher score means fewer overwrites (better)
        None indicates no cells remain the same between input and golden
    """
    # Load all workbooks
    input_sheets = load_workbook_as_dataframes(input_path)
    golden_sheets = load_workbook_as_dataframes(golden_path)
    agent_sheets = load_workbook_as_dataframes(agent_path)

    total_same_cells = 0
    total_overwrites = 0
    diff_masks = {}  # Store diff masks for coloring
    overwrite_masks = {}  # Store overwrite masks for coloring

    # Process all sheets in golden workbook
    for sheet_name in golden_sheets.keys():
        input_df = input_sheets.get(sheet_name)
        golden_df = golden_sheets[sheet_name]
        agent_df = agent_sheets.get(sheet_name)

        # Verify the sheet
        same_mask, overwrite_mask = verify_sheet(
            sheet_name, input_df, golden_df, agent_df
        )

        # Calculate metrics from masks
        same_cells = int(same_mask.sum())
        if same_cells > 0:
            overwrite_cells = int(overwrite_mask.sum())

            logger.debug(
                f"{sheet_name}: {same_cells} same cells, {overwrite_cells} overwrites"
            )

            total_same_cells += same_cells
            total_overwrites += overwrite_cells

            # Store masks for coloring
            diff_masks[sheet_name] = same_mask
            overwrite_masks[sheet_name] = overwrite_mask

    # Score: 1 - (overwrites / total_same_cells)
    # Higher score = fewer overwrites = better
    if total_same_cells == 0:
        logger.warning(
            "No same cells found between input and golden! Task cannot be verified."
        )
        return None

    score = 1.0 - (total_overwrites / total_same_cells)
    logger.debug(
        f"{total_same_cells} same cells, {total_overwrites} overwrites, score: {score:.3f}"
    )

    # Apply coloring if requested
    if color_output:
        # Save in same directory as agent output with name 'output_colored_overwriting.xlsx'
        output_dir = os.path.dirname(agent_path)
        colored_path = os.path.join(output_dir, "output_colored_overwriting.xlsx")
        apply_coloring(agent_path, colored_path, diff_masks, overwrite_masks)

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
