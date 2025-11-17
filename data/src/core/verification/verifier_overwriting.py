#!/usr/bin/env python3
"""
Overwriting verifier using pandas with calamine engine.

This verifier detects cells that were incorrectly modified by the agent.
It measures overwrites relative to cells that needed to be added:
1. Identifies cells that are empty in input but filled in golden (newly filled cells)
2. Identifies cells that were incorrectly overwritten by the agent
3. Calculates score as: 1 - (overwritten_cells / newly_filled_cells)

Score = 1 - (overwritten_cells / newly_filled_cells)
Higher score means fewer overwrites relative to the work that needed to be done.
"""

import logging
import os

import numpy as np
import pandas as pd

from data.src.core.verification.verifier_utils.dataframe_utils import (
    align_multiple_dataframes,
    exceeds_tolerance,
    load_workbook_as_dataframes,
    to_numeric_array,
)
from data.src.core.verification.verifier_utils.openpyxl_utils import (
    apply_coloring,
)

logger = logging.getLogger(__name__)


def values_equal(df1: pd.DataFrame, df2: pd.DataFrame) -> np.ndarray:
    """
    Check if two dataframes have equal values.
    Uses tolerance-based comparison for numeric cells, exact match for text.

    Args:
        df1: First DataFrame
        df2: Second DataFrame

    Returns:
        Boolean mask where True means values are equal
    """
    # Convert to numeric arrays
    arr1 = to_numeric_array(df1)
    arr2 = to_numeric_array(df2)

    # Check which cells are numeric in both dataframes
    both_numeric = ~np.isnan(arr1) & ~np.isnan(arr2)

    # For numeric cells: equal if within tolerance
    numeric_equal = ~exceeds_tolerance(arr1, arr2)

    # For text cells: equal if strings match
    string_equal = (df1.astype(str) == df2.astype(str)).values

    # Use numeric comparison for numeric cells, string comparison otherwise
    result = np.where(both_numeric, numeric_equal, string_equal)
    return result.astype(bool)  # Ensure boolean dtype


def find_overwritten_cells(
    input_df: pd.DataFrame,
    golden_df: pd.DataFrame,
    agent_df: pd.DataFrame,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Find cells that were incorrectly overwritten by the agent.

    Args:
        input_df: Input DataFrame
        golden_df: Golden DataFrame
        agent_df: Agent's output DataFrame

    Returns:
        Tuple of (diff_mask, overwrite_mask) where:
        - diff_mask: Boolean mask of cells that are empty in input but filled in golden (newly filled cells)
        - overwrite_mask: Boolean mask of cells that were incorrectly overwritten
    """
    # Align all three dataframes to the same dimensions
    input_aligned, golden_aligned, agent_aligned = align_multiple_dataframes(
        input_df, golden_df, agent_df
    )

    # Newly filled cells: empty in input but filled in golden
    empty_in_input = input_aligned.isna()
    non_empty_in_golden = golden_aligned.notna()
    diff_mask = (empty_in_input & non_empty_in_golden).values

    # Cells that shouldn't change: input == golden and non-empty in input
    non_empty_in_input = input_aligned.notna()
    input_equals_golden = values_equal(input_aligned, golden_aligned)
    shouldnt_change = np.logical_and(input_equals_golden, non_empty_in_input.values)

    # Overwrites: agent changed cells that shouldn't change
    input_equals_agent = values_equal(input_aligned, agent_aligned)
    overwrite_mask = np.logical_and(shouldnt_change, ~input_equals_agent)

    return diff_mask, overwrite_mask


def verify_sheet(
    sheet_name: str,
    input_df: pd.DataFrame | None,
    golden_df: pd.DataFrame,
    agent_df: pd.DataFrame | None,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Verify a single sheet for overwriting errors.

    Args:
        sheet_name: Name of the sheet being verified
        input_df: Input DataFrame (None if sheet is missing)
        golden_df: Golden/expected DataFrame
        agent_df: Agent's output DataFrame (None if sheet is missing)

    Returns:
        Tuple of (diff_mask, overwrite_mask) where:
        - diff_mask: Boolean mask of cells that are empty in input but filled in golden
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

        # Find empty cells in input and non-empty cells in golden
        empty_in_input = input_aligned.isna()
        non_empty_in_golden = golden_aligned.notna()
        diff_mask = np.logical_and(empty_in_input.values, non_empty_in_golden.values)

        return diff_mask, np.zeros_like(diff_mask, dtype=bool)

    # Find overwritten cells
    diff_mask, overwrite_mask = find_overwritten_cells(input_df, golden_df, agent_df)

    return diff_mask, overwrite_mask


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
    2. Identifies cells that are empty in input but filled in golden (newly filled cells)
    3. Identifies cells that were incorrectly overwritten by the agent
    4. Calculates score as: 1 - (overwritten_cells / newly_filled_cells)

    Args:
        input_path: Path to input workbook
        golden_path: Path to golden/expected output workbook
        agent_path: Path to agent's output workbook
        task_metadata: Optional task metadata (unused by this verifier, for signature compatibility)
        color_output: If True, save a colored version as 'output_colored_overwriting.xlsx'
                     Green borders = newly filled cells, Yellow highlight = overwritten cells

    Returns:
        Score as a float between 0.0 and 1.0, or None if task cannot be verified
        Higher score means fewer overwrites (better)
        None indicates no cells were newly filled between input and golden
    """
    # Load all workbooks
    input_sheets = load_workbook_as_dataframes(input_path)
    golden_sheets = load_workbook_as_dataframes(golden_path)
    agent_sheets = load_workbook_as_dataframes(agent_path)

    total_diff_cells = 0
    total_overwrites = 0
    diff_masks = {}  # Store diff masks for coloring
    overwrite_masks = {}  # Store overwrite masks for coloring

    # Process all sheets in golden workbook
    for sheet_name in golden_sheets.keys():
        input_df = input_sheets.get(sheet_name)
        golden_df = golden_sheets[sheet_name]
        agent_df = agent_sheets.get(sheet_name)

        # Verify the sheet
        diff_mask, overwrite_mask = verify_sheet(sheet_name, input_df, golden_df, agent_df)

        # Calculate metrics from masks
        diff_cells = int(diff_mask.sum())
        if diff_cells > 0:
            overwrite_cells = int(overwrite_mask.sum())

            logger.debug(
                f"  Sheet '{sheet_name}': {diff_cells} newly filled cells, "
                f"{overwrite_cells} overwrites"
            )

            total_diff_cells += diff_cells
            total_overwrites += overwrite_cells

            # Store masks for coloring
            diff_masks[sheet_name] = diff_mask
            overwrite_masks[sheet_name] = overwrite_mask

    # Score: 1 - (overwrites / total_diff_cells)
    # Higher score = fewer overwrites = better
    if total_diff_cells == 0:
        logger.warning(
            f"No newly filled cells found between input and golden for {input_path}! Task cannot be verified."
        )
        return None

    score = 1.0 - (total_overwrites / total_diff_cells)
    logger.debug(
        f"Overwriting verification: {total_diff_cells} newly filled cells, "
        f"{total_overwrites} overwrites, score: {score:.3f} (before clamping)"
    )

    # Apply coloring if requested
    if color_output:
        # Save in same directory as agent output with name 'output_colored_overwriting.xlsx'
        output_dir = os.path.dirname(agent_path)
        colored_path = os.path.join(output_dir, "output_colored_overwriting.xlsx")
        apply_coloring(agent_path, colored_path, diff_masks, overwrite_masks)

    return max(score, 0.0)


if __name__ == "__main__":
    """
    Example usage:
        uv run -m src.core.verification.verifier_overwriting
    """

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    output = "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks/GoogleMeta_Combination_Turn2_Correction/GoogleMeta Combination Turn2 Correction/Golden_GoogleMeta_Combination_Turn2.xlsx"
    golden = "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks/GoogleMeta_Combination_Turn2_Correction/GoogleMeta Combination Turn2 Correction/Golden_GoogleMeta_Combination_Turn2.xlsx"
    init = "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks/GoogleMeta_Combination_Turn2_Correction/GoogleMeta Combination Turn2 Correction/Init_GoogleMeta_Combination_Turn2_Correction.xlsx"

    score = verify(
        input_path=init,
        golden_path=golden,
        agent_path=output,
        color_output=True,
    )

    logger.info(f"Score: {score}")
