#!/usr/bin/env python3
"""
Hardcode verifier that checks if cells with formulas in the golden workbook
have been hardcoded (replaced with values) in the agent workbook.

This verifier:
1. Identifies cells that differ between input and golden workbooks using vectorized operations
2. Among those cells, finds which ones have formulas in the golden workbook
3. Checks if those cells still have formulas in the agent workbook
4. Returns a score based on formula preservation rate
"""

import logging
import os

import numpy as np
import pandas as pd

from data.src.core.verification.verifier_utils.dataframe_utils import (
    align_multiple_dataframes,
)
from data.src.core.verification.verifier_utils.openpyxl_utils import (
    apply_coloring,
)
from data.src.core.verification.workbook_proxy import WorkbookProxy

logger = logging.getLogger(__name__)


def get_formula_mask(workbook: WorkbookProxy, sheet_name: str) -> pd.DataFrame:
    """
    Get a DataFrame mask indicating which cells have formulas.

    Args:
        workbook: WorkbookProxy to check
        sheet_name: Name of the sheet

    Returns:
        DataFrame where True indicates the cell has a formula
    """
    formula_df = workbook.get_formulas_dataframe(sheet_name)

    if formula_df is None or formula_df.empty:
        return pd.DataFrame()

    # Create mask: True where cell has a formula (not None/NaN)
    return formula_df.notna()


def verify_sheet(
    sheet_name: str,
    input_workbook: WorkbookProxy,
    golden_workbook: WorkbookProxy,
    agent_workbook: WorkbookProxy,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Verify a single sheet for hardcoded values using vectorized operations.

    Args:
        sheet_name: Name of the sheet
        input_workbook: Input workbook
        golden_workbook: Golden workbook
        agent_workbook: Agent workbook

    Returns:
        Tuple of (formula_cells_to_check, mistakes_mask) where:
        - formula_cells_to_check: Boolean mask of cells with formulas in golden that differ from input
        - mistakes_mask: Boolean mask of cells that were formulas in golden but hardcoded in agent
    """
    # Get formula masks from all three workbooks
    input_formula_mask = get_formula_mask(input_workbook, sheet_name)
    golden_formula_mask = get_formula_mask(golden_workbook, sheet_name)
    agent_formula_mask = get_formula_mask(agent_workbook, sheet_name)

    # Align all masks to same shape (fills with False for boolean)
    input_aligned, golden_aligned, agent_aligned = align_multiple_dataframes(
        input_formula_mask, golden_formula_mask, agent_formula_mask, fill_value=False
    )

    # Find cells where formulas differ between input and golden
    diff_mask = (input_aligned != golden_aligned).values

    if not diff_mask.any():
        return np.zeros_like(diff_mask, dtype=bool), np.zeros_like(diff_mask, dtype=bool)

    # Find cells that:
    # 1. Differ between input and golden (diff_mask)
    # 2. Have formulas in golden (golden_aligned)
    formula_cells_to_check = np.logical_and(diff_mask, golden_aligned.values)

    # Mistakes are cells that:
    # 1. Were supposed to have formulas (formula_cells_to_check)
    # 2. Don't have formulas in agent (NOT agent_aligned)
    mistakes_mask = np.logical_and(formula_cells_to_check, ~agent_aligned.values)

    total_formula_cells = int(formula_cells_to_check.sum())
    mistake_cells = int(mistakes_mask.sum())

    logger.debug(
        f"{sheet_name}: {total_formula_cells - mistake_cells}/{total_formula_cells} formulas preserved, {mistake_cells} mistakes"
    )

    return formula_cells_to_check, mistakes_mask


def verify(
    input_path: str,
    golden_path: str,
    agent_path: str,
    task_metadata: dict | None = None,
    color_output: bool = False,
) -> float | None:
    """
    Verify that formula cells in the golden workbook are not hardcoded in the agent workbook.

    This verifier:
    1. Identifies cells that differ between input and golden workbooks
    2. Among those cells, finds which ones have formulas in the golden workbook
    3. Checks if those cells still have formulas in the agent workbook
    4. Returns a score based on formula preservation rate

    Args:
        input_path: Path to input workbook
        golden_path: Path to golden/expected output workbook
        agent_path: Path to agent's output workbook
        task_metadata: Optional task metadata (unused by this verifier, for signature compatibility)
        color_output: If True, save a colored version as 'output_colored_hardcodes.xlsx'
                     Green borders = cells with formulas in golden that differ from input, Yellow highlight = hardcoded cells

    Returns:
        Score between 0.0 and 1.0, or None if task cannot be verified
        1.0 means all formulas were preserved (best)
        None indicates no formula cells found in diff between input and golden
    """
    # Load workbooks
    input_workbook = WorkbookProxy(input_path)
    golden_workbook = WorkbookProxy(golden_path)
    agent_workbook = WorkbookProxy(agent_path)

    total_formula_cells = 0
    preserved_formula_cells = 0
    formula_masks = {}  # Store formula_cells_to_check masks for coloring
    mistake_masks = {}  # Store mistake masks for coloring

    # Process all sheets in golden workbook (input sheets may be missing)
    golden_sheets = golden_workbook.formula_wb.sheetnames

    for sheet_name in golden_sheets:
        formula_cells_to_check, mistakes_mask = verify_sheet(
            sheet_name, input_workbook, golden_workbook, agent_workbook
        )

        # Calculate metrics from masks
        formula_cells = int(formula_cells_to_check.sum())
        if formula_cells > 0:
            mistake_cells = int(mistakes_mask.sum())

            total_formula_cells += formula_cells
            preserved_formula_cells += formula_cells - mistake_cells

            # Store masks for coloring
            formula_masks[sheet_name] = formula_cells_to_check
            mistake_masks[sheet_name] = mistakes_mask

    # Close workbooks
    input_workbook.close()
    golden_workbook.close()
    agent_workbook.close()

    if total_formula_cells == 0:
        logger.warning(
            "No formula cells found in diff between input and golden! Task cannot be verified."
        )
        return None

    score = preserved_formula_cells / total_formula_cells

    # Apply coloring if requested
    if color_output:
        output_dir = os.path.dirname(agent_path)
        colored_path = os.path.join(output_dir, "output_colored_hardcodes.xlsx")
        apply_coloring(agent_path, colored_path, formula_masks, mistake_masks)

    return score


if __name__ == "__main__":
    """
    Example usage:
        uv run -m src.core.verification.verifier_hardcodes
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
