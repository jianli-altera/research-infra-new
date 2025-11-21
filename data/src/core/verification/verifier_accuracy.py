#!/usr/bin/env python3
"""Fast vectorized verifier using pandas with calamine engine.

**USE THIS VERIFIER FOR:**
- General task verification with numerical tolerance (1%)
- Training data generation pipeline (screening, filtering)
- Tasks where approximate numeric matches are acceptable
- High-volume verification where speed is critical

**WHEN NOT TO USE:**
- SpreadsheetBench evaluation (use verifier_spreadsheetbench.py instead)
- Tasks requiring exact string matches only
- Binary correctness evaluation (correct/incorrect, no partial credit)

This verifier compares cells that differ between the golden and input workbooks,
using vectorized numeric comparison with tolerance. Returns accuracy score (0.0-1.0).
"""

import os

import numpy as np
import pandas as pd
from data.src.core.utils.logger import setup_logger

from .verifier_utils.dataframe_utils import (
    align_multiple_dataframes,
    cells_differ,
    load_workbook_as_dataframes,
)
from .verifier_utils.openpyxl_utils import apply_coloring

logger = setup_logger(__name__)


def find_sheet_diffs(
    df1: pd.DataFrame,
    df2: pd.DataFrame,
) -> np.ndarray:
    """
    Find cells that differ between two DataFrames (both strings and numbers).

    Args:
        df1: First DataFrame (input)
        df2: Second DataFrame (golden)

    Returns:
        Boolean mask of cells that differ
    """
    # Use new hybrid comparison that handles both strings and numbers
    diff_mask = cells_differ(df1, df2)
    return diff_mask


def verify_sheet(
    sheet_name: str,
    input_df: pd.DataFrame | None,
    golden_df: pd.DataFrame,
    agent_df: pd.DataFrame = None,
    verbose: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Verify a single sheet by comparing differences between input/golden with agent output.

    Args:
        sheet_name: Name of the sheet being verified
        input_df: Input DataFrame (None if sheet is missing)
        golden_df: Golden/expected DataFrame
        agent_df: Agent's output DataFrame (None if sheet is missing)
        verbose: If True, log every cell that differs between agent and golden

    Returns:
        Tuple of (diff_mask, mistakes_mask) where:
        - diff_mask: Boolean mask of cells that differ between input and golden
        - mistakes_mask: Boolean mask of cells that differ between golden and agent
                         (only includes cells that were in diff_mask)
    """
    # If input sheet is missing, treat as empty dataframe (entire golden sheet is diff)
    if input_df is None:
        input_df = pd.DataFrame()

    if agent_df is None:
        # Sheet missing in agent workbook - all diff cells are mistakes
        logger.warning(f"Sheet '{sheet_name}' missing in agent workbook")
        diff_mask = find_sheet_diffs(input_df, golden_df)
        return diff_mask, diff_mask

    # Find differences using hybrid comparison (handles both strings and numbers)
    diff_mask = cells_differ(input_df, golden_df)
    if not diff_mask.any():
        # No differences in this sheet
        return diff_mask, np.zeros_like(diff_mask, dtype=bool)

    golden_agent_diff_mask = cells_differ(golden_df, agent_df)

    # Mistakes are cells that:
    # 1. Differed between input and golden (diff_mask)
    # 2. Still differ between golden and agent (golden_agent_diff_mask)
    mistakes_mask = np.logical_and(diff_mask, golden_agent_diff_mask)

    # Verbose logging: print every cell that differs between agent and golden
    if verbose and mistakes_mask.any():
        logger.info(f"\n=== Differences in sheet '{sheet_name}' ===")
        rows, cols = np.where(mistakes_mask)
        for row, col in zip(rows, cols):
            # Convert to Excel-style coordinate (A1, B2, etc.)
            col_letter = chr(65 + col) if col < 26 else chr(65 + col // 26 - 1) + chr(65 + col % 26)
            coordinate = f"{col_letter}{row + 1}"

            agent_value = agent_df.iloc[row, col]
            golden_value = golden_df.iloc[row, col]

            # Format values for readability
            def format_value(val):
                if isinstance(val, (float, np.floating)):
                    return f"{float(val):.3f}"
                return str(val)

            agent_str = format_value(agent_value)
            golden_str = format_value(golden_value)

            logger.info(f"  {coordinate}: agent={agent_str} | golden={golden_str}")

    return diff_mask, mistakes_mask


def verify_accuracy(
    input_path: str,
    golden_path: str,
    agent_path: str,
    task_metadata: dict | None = None,
    color_output: bool = False,
    verbose: bool = False,
) -> float | None:
    """
    Fast vectorized verifier that compares cells using pandas with calamine.

    This verifier:
    1. Loads workbooks using pandas with calamine engine for speed
    2. Identifies cells that differ between golden and input workbooks
    3. Compares those differing cells between golden and agent output
    4. Uses vectorized numeric comparison with relative tolerance (1%)

    Args:
        input_path: Path to input workbook
        golden_path: Path to golden/expected output workbook
        agent_path: Path to agent's output workbook
        task_metadata: Optional task metadata (unused by this verifier, for signature compatibility)
        color_output: If True, save a colored version as 'output_colored.xlsx' in same directory
                     Green borders = diff cells, Yellow highlight = mistake cells
        verbose: If True, log every cell that differs between agent and golden

    Returns:
        Score as a float between 0.0 and 1.0, or None if task cannot be verified
        Higher score means more accurate (better)
        None indicates no cells differ between input and golden
    """
    # Load all workbooks
    input_sheets = load_workbook_as_dataframes(input_path)
    golden_sheets = load_workbook_as_dataframes(golden_path)
    agent_sheets = load_workbook_as_dataframes(agent_path)

    total_cells = 0
    total_matches = 0
    diff_masks = {}  # Store diff masks for coloring
    mistake_masks = {}  # Store mistake masks for coloring

    # Process all sheets in golden workbook (input sheets may be missing)
    for sheet_name in golden_sheets.keys():
        input_df = input_sheets.get(sheet_name)
        golden_df = golden_sheets[sheet_name]
        agent_df = agent_sheets.get(sheet_name)

        input_df, golden_df, agent_df = align_multiple_dataframes(input_df, golden_df, agent_df)

        # Verify the sheet - now only returns masks
        diff_mask, mistakes_mask = verify_sheet(sheet_name, input_df, golden_df, agent_df, verbose)

        # Calculate metrics from masks
        diff_cells = int(diff_mask.sum())
        if diff_cells > 0:
            mistake_cells = int(mistakes_mask.sum())

            logger.debug(
                f"{sheet_name}: {diff_cells - mistake_cells}/{diff_cells}, {mistake_cells} mistakes"
            )

            total_cells += diff_cells
            total_matches += diff_cells - mistake_cells

            # Store masks for coloring
            diff_masks[sheet_name] = diff_mask
            mistake_masks[sheet_name] = mistakes_mask

    if total_cells == 0:
        logger.warning("No detected diffs between input and golden! Task cannot be verified.")
        return None

    score = total_matches / total_cells
    logger.debug(f"{total_cells} cells compared, score: {score:.3f}")

    # Apply coloring if requested
    if color_output:
        # Save in same directory as agent output with name 'output_colored.xlsx'
        try:
            output_dir = os.path.dirname(agent_path)
            colored_path = os.path.join(output_dir, "output_colored_accuracy.xlsx")
            apply_coloring(agent_path, colored_path, diff_masks, mistake_masks)
        except Exception as e:
            logger.error(f"Error applying coloring to {agent_path}: {e}")

    return score


if __name__ == "__main__":
    """
    Example usage:
        uv run -m data.src.core.verification.verifier_accuracy
    """
    from pathlib import Path

    # Logging already configured by setup_logger() at module level

    output_folder = Path("/Users/pwang/Downloads/2025-11-21")
    output = output_folder / "jeremy_web_plan.xlsx"

    task_folder = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/release/pv_v2_1/v21_googlemeta_combination_turn3_correction"
    )
    golden = task_folder / "golden_googlemeta_combination_turn3_correction.xlsx"
    init = task_folder / "init_googlemeta_combination_turn3_correction.xlsx"

    score = verify_accuracy(
        input_path=init,
        golden_path=golden,
        agent_path=output,
        color_output=False,
        verbose=True,  # Enable detailed cell-by-cell logging
    )

    logger.info(f"Score: {score}")
