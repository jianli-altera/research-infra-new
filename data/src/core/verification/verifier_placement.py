#!/usr/bin/env python3
"""
Placement verifier using pandas with calamine engine.

This verifier detects cells that were incorrectly placed by the agent.
It measures misplacements relative to cells that needed to be added:
1. Identifies cells that are empty in input but filled in golden (newly filled cells)
2. Identifies cells that are empty in golden but non-empty in agent (misplacements)
3. Calculates score as: 1 - (misplaced_cells / newly_filled_cells)

Score = 1 - (misplaced_cells / newly_filled_cells)
Higher score means fewer misplacements relative to the work that needed to be done.
"""

import logging
import os

import numpy as np
import pandas as pd

from data.src.core.verification.verifier_utils.dataframe_utils import (
    align_multiple_dataframes,
    load_workbook_as_dataframes,
)
from data.src.core.verification.verifier_utils.openpyxl_utils import (
    apply_coloring,
)

logger = logging.getLogger(__name__)


def find_misplaced_cells(
    input_df: pd.DataFrame,
    golden_df: pd.DataFrame,
    agent_df: pd.DataFrame,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Find cells that were incorrectly placed by the agent.

    Args:
        input_df: Input DataFrame
        golden_df: Golden DataFrame
        agent_df: Agent's output DataFrame

    Returns:
        Tuple of (diff_mask, misplaced_mask) where:
        - diff_mask: Boolean mask of cells that are empty in input but filled in golden (newly filled cells)
        - misplaced_mask: Boolean mask of cells that were incorrectly placed
    """
    # Align all three dataframes to the same dimensions
    input_aligned, golden_aligned, agent_aligned = align_multiple_dataframes(
        input_df, golden_df, agent_df
    )

    # Find empty cells in input
    empty_in_input = input_aligned.isna()

    # Find non-empty cells in golden
    non_empty_in_golden = golden_aligned.notna()

    # Newly filled cells: empty in input but filled in golden (this is the new diff_mask)
    diff_mask = np.logical_and(empty_in_input.values, non_empty_in_golden.values)

    # Find empty cells in golden (should remain empty)
    golden_empty_mask = golden_aligned.isna()

    # Find non-empty cells in agent (has content)
    agent_non_empty_mask = agent_aligned.notna()

    # Misplaced cells are:
    # 1. Empty in golden (should remain empty)
    # 2. Not empty in agent (has content placed there)
    misplaced_mask = np.logical_and(golden_empty_mask.values, agent_non_empty_mask.values)

    return diff_mask, misplaced_mask


def verify_sheet(
    sheet_name: str,
    input_df: pd.DataFrame | None,
    golden_df: pd.DataFrame,
    agent_df: pd.DataFrame | None,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Verify a single sheet for placement errors.

    Args:
        sheet_name: Name of the sheet being verified
        input_df: Input DataFrame (None if sheet is missing)
        golden_df: Golden/expected DataFrame
        agent_df: Agent's output DataFrame (None if sheet is missing)

    Returns:
        Tuple of (diff_mask, misplaced_mask) where:
        - diff_mask: Boolean mask of cells that are empty in input but filled in golden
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

        # Find empty cells in input and non-empty cells in golden
        empty_in_input = input_aligned.isna()
        non_empty_in_golden = golden_aligned.notna()
        diff_mask = np.logical_and(empty_in_input.values, non_empty_in_golden.values)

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
    2. Identifies cells that are empty in input but filled in golden (newly filled cells)
    3. Identifies cells that are empty in golden but non-empty in agent (misplacements)
    4. Calculates score as: 1 - (misplaced_cells / newly_filled_cells)

    Args:
        input_path: Path to input workbook
        golden_path: Path to golden/expected output workbook
        agent_path: Path to agent's output workbook
        task_metadata: Optional task metadata (unused by this verifier, for signature compatibility)
        color_output: If True, save a colored version as 'output_colored_placement.xlsx'
                     Green borders = newly filled cells, Red highlight = misplaced cells

    Returns:
        Score as a float between 0.0 and 1.0, or None if task cannot be verified
        Higher score means fewer misplacements (better)
        None indicates no cells were newly filled between input and golden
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
        diff_mask, misplaced_mask = verify_sheet(sheet_name, input_df, golden_df, agent_df)

        # Calculate metrics from masks
        diff_cells = int(diff_mask.sum())
        if diff_cells > 0:
            misplaced_cells = int(misplaced_mask.sum())

            logger.debug(
                f"{sheet_name}: {diff_cells} newly filled cells, {misplaced_cells} misplacements"
            )

            total_diff_cells += diff_cells
            total_misplacements += misplaced_cells

            # Store masks for coloring
            diff_masks[sheet_name] = diff_mask
            misplaced_masks[sheet_name] = misplaced_mask

    if total_diff_cells == 0:
        logger.warning(
            f"No newly filled cells found between input and golden for {input_path}! Task cannot be verified."
        )
        return None

    # Score: 1 - (misplacements / total_diff_cells)
    # Higher score = fewer misplacements = better
    score = 1.0 - (total_misplacements / total_diff_cells)
    logger.debug(
        f"{total_diff_cells} newly filled cells, {total_misplacements} misplacements, score: {score:.3f}"
    )

    # Apply coloring if requested
    if color_output:
        # Save in same directory as agent output with name 'output_colored_placement.xlsx'
        output_dir = os.path.dirname(agent_path)
        colored_path = os.path.join(output_dir, "output_colored_placement.xlsx")
        apply_coloring(agent_path, colored_path, diff_masks, misplaced_masks)

    return max(score, 0.0)


if __name__ == "__main__":
    """
    Example usage:
        uv run -m src.core.verification.verifier_placement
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
