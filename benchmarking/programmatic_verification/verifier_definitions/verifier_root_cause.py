#!/usr/bin/env python3
"""
Root cause verifier that marks cells as incorrect only if BOTH formula and value are incorrect.

This verifier:
1. Identifies cells that differ between input and golden workbooks
2. For those cells, checks both formulas and values in the agent workbook
3. Marks cells as correct if either formula OR value matches golden (when formulas exist)
4. Only marks cells as incorrect when BOTH formula AND value are wrong
5. Special case: If both golden and agent cells have no formula, only values are compared

The special case handles cells with plain values (no formulas) - these are marked
incorrect if the values differ, since there's no formula to provide an alternative
correctness criterion.
"""

import logging
import os
from typing import Tuple

import numpy as np
import pandas as pd
from benchmarking.programmatic_verification.verifier_utils.compare_formula_equivalence import (
    compare_formula_equivalence,
)
from benchmarking.programmatic_verification.verifier_utils.dataframe_utils import (
    align_multiple_dataframes,
    exceeds_tolerance,
    to_numeric_array,
)
from benchmarking.programmatic_verification.verifier_utils.openpyxl_utils import (
    apply_coloring,
)
from benchmarking.programmatic_verification.workbook_proxy import WorkbookProxy

logger = logging.getLogger(__name__)


def compare_formulas(
    formula1: pd.DataFrame, formula2: pd.DataFrame
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Compare two formula DataFrames and return masks for formula differences and blank formulas.

    Uses the compare_formula_equivalence function to check if formulas are functionally
    equivalent even if they have different syntax.

    Args:
        formula1: First formula DataFrame (golden)
        formula2: Second formula DataFrame (agent)

    Returns:
        Tuple of (formulas_differ, both_blank) where:
        - formulas_differ: Boolean mask where True indicates formulas are NOT equivalent
        - both_blank: Boolean mask where True indicates both formulas are blank/missing
    """
    # Align DataFrames to same shape
    f1_aligned, f2_aligned = align_multiple_dataframes(formula1, formula2)

    # Convert None/NaN to empty string for comparison
    f1_str = f1_aligned.fillna("").astype(str)
    f2_str = f2_aligned.fillna("").astype(str)

    # Check where both formulas are blank (empty or just whitespace)
    f1_blank = (f1_str == "") | (f1_str.map(lambda x: str(x).strip() == ""))
    f2_blank = (f2_str == "") | (f2_str.map(lambda x: str(x).strip() == ""))
    both_blank = (f1_blank & f2_blank).values

    # Initialize result array for formula differences
    formulas_differ = np.zeros(f1_str.shape, dtype=bool)

    # Compare each pair of formulas
    for i in range(f1_str.shape[0]):
        for j in range(f1_str.shape[1]):
            f1_val = str(f1_str.iloc[i, j]).strip()
            f2_val = str(f2_str.iloc[i, j]).strip()

            # If both are blank, they're considered equal
            if not f1_val and not f2_val:
                formulas_differ[i, j] = False
            # If only one is blank, they're different
            elif not f1_val or not f2_val:
                formulas_differ[i, j] = True
            else:
                # Use compare_formula_equivalence to check functional equivalence
                try:
                    is_equivalent, _ = compare_formula_equivalence(f1_val, f2_val)
                    formulas_differ[i, j] = not is_equivalent
                except Exception as e:
                    # If comparison fails, fall back to string comparison
                    logger.debug(f"Formula comparison failed at ({i},{j}): {e}")
                    formulas_differ[i, j] = f1_val != f2_val

    return formulas_differ, both_blank


def verify_sheet(
    sheet_name: str,
    input_workbook: WorkbookProxy,
    golden_workbook: WorkbookProxy,
    agent_workbook: WorkbookProxy,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Verify a single sheet using root cause analysis.

    Args:
        sheet_name: Name of the sheet being verified
        input_workbook: WorkbookProxy for input workbook
        golden_workbook: WorkbookProxy for golden workbook
        agent_workbook: WorkbookProxy for agent workbook

    Returns:
        Tuple of (diff_mask, mistakes_mask) where:
        - diff_mask: Boolean mask of cells that differ between input and golden
        - mistakes_mask: Boolean mask of cells where BOTH formula AND value are incorrect
    """
    # Get value DataFrames
    input_values = input_workbook.get_values_dataframe(sheet_name)
    golden_values = golden_workbook.get_values_dataframe(sheet_name)
    agent_values = agent_workbook.get_values_dataframe(sheet_name)

    # Handle missing sheets
    if input_values is None:
        input_values = pd.DataFrame()
    if golden_values is None:
        logger.warning(f"Sheet '{sheet_name}' missing in golden workbook")
        return np.array([[False]]), np.array([[False]])
    if agent_values is None:
        logger.warning(f"Sheet '{sheet_name}' missing in agent workbook")
        # If agent sheet is missing, all diff cells are mistakes
        input_arr = to_numeric_array(input_values)
        golden_arr = to_numeric_array(golden_values)
        diff_mask = exceeds_tolerance(input_arr, golden_arr)
        return diff_mask, diff_mask

    # Get formula DataFrames
    golden_formulas = golden_workbook.get_formulas_dataframe(sheet_name)
    agent_formulas = agent_workbook.get_formulas_dataframe(sheet_name)

    if golden_formulas is None:
        golden_formulas = pd.DataFrame()
    if agent_formulas is None:
        agent_formulas = pd.DataFrame()

    # Align all value DataFrames to the same dimensions
    input_aligned, golden_aligned, agent_aligned = align_multiple_dataframes(
        input_values, golden_values, agent_values
    )

    # Convert to numeric arrays for value comparison
    input_arr = to_numeric_array(input_aligned)
    golden_arr = to_numeric_array(golden_aligned)
    agent_arr = to_numeric_array(agent_aligned)

    # Find cells that differ between input and golden (the cells we care about)
    diff_mask = exceeds_tolerance(input_arr, golden_arr)

    if not diff_mask.any():
        # No differences in this sheet
        return diff_mask, np.zeros_like(diff_mask, dtype=bool)

    # Check if VALUES are different between golden and agent
    values_differ = exceeds_tolerance(golden_arr, agent_arr)

    # Check if FORMULAS are different between golden and agent, and where both are blank
    formulas_differ, both_formulas_blank = compare_formulas(
        golden_formulas, agent_formulas
    )

    # Resize formula comparison masks to match value mask if needed
    if formulas_differ.shape != values_differ.shape:
        # Pad or truncate to match
        min_rows = min(formulas_differ.shape[0], values_differ.shape[0])
        min_cols = min(formulas_differ.shape[1], values_differ.shape[1])

        # Create new masks with the same shape as values_differ
        formulas_differ_resized = np.ones_like(values_differ, dtype=bool)
        formulas_differ_resized[:min_rows, :min_cols] = formulas_differ[
            :min_rows, :min_cols
        ]
        formulas_differ = formulas_differ_resized

        both_blank_resized = np.zeros_like(values_differ, dtype=bool)
        both_blank_resized[:min_rows, :min_cols] = both_formulas_blank[
            :min_rows, :min_cols
        ]
        both_formulas_blank = both_blank_resized

    # A cell is a mistake if:
    # 1. Both formulas are blank AND values differ (no formula to compare, so only values matter)
    # 2. OR both formula AND value are incorrect (when at least one has a formula)
    #
    # Special case: if both formulas are blank, we only look at values
    # Normal case: if at least one has a formula, both formula and value must be wrong
    both_incorrect = np.where(
        both_formulas_blank,
        values_differ,  # If both formulas blank, only check values
        values_differ & formulas_differ,  # Otherwise, both must be wrong
    )

    # Mistakes are cells that:
    # 1. Differed between input and golden (diff_mask)
    # 2. Meet our criteria for being incorrect (both_incorrect)
    mistakes_mask = diff_mask & both_incorrect

    return diff_mask, mistakes_mask


def verify(
    input_path: str,
    golden_path: str,
    agent_path: str,
    task_metadata: dict | None = None,
    color_output: bool = False,
) -> float | None:
    """
    Root cause verifier that marks cells incorrect only when BOTH formula and value are wrong.

    This verifier:
    1. Identifies cells that differ between input and golden workbooks
    2. For those cells, checks both formulas and values in agent output
    3. Marks cells as correct if either formula OR value matches golden (when formulas exist)
    4. Only marks as incorrect when BOTH formula AND value are wrong
    5. Special case: If both cells have no formula, only values are compared

    Args:
        input_path: Path to input workbook
        golden_path: Path to golden/expected output workbook
        agent_path: Path to agent's output workbook
        task_metadata: Optional task metadata (unused by this verifier)
        color_output: If True, save a colored version as 'output_colored_root_cause.xlsx'
                     Green borders = diff cells, Yellow highlight = mistake cells

    Returns:
        Score as a float between 0.0 and 1.0, or None if task cannot be verified
        Higher score means better (fewer cells with both formula AND value wrong)
        None indicates no cells differ between input and golden
    """
    # Load workbooks using WorkbookProxy
    try:
        input_workbook = WorkbookProxy(input_path)
        golden_workbook = WorkbookProxy(golden_path)
        agent_workbook = WorkbookProxy(agent_path)
    except Exception as e:
        logger.error(f"Error loading workbooks: {e}")
        return None

    total_cells = 0
    total_matches = 0
    diff_masks = {}  # Store diff masks for coloring
    mistake_masks = {}  # Store mistake masks for coloring

    # Process all sheets in golden workbook
    for sheet_name in golden_workbook.value_wb.sheetnames:
        # Verify the sheet
        diff_mask, mistakes_mask = verify_sheet(
            sheet_name, input_workbook, golden_workbook, agent_workbook
        )

        # Calculate metrics from masks
        diff_cells = int(diff_mask.sum())
        if diff_cells > 0:
            mistake_cells = int(mistakes_mask.sum())

            logger.debug(
                f"{sheet_name}: {diff_cells - mistake_cells}/{diff_cells} correct, "
                f"{mistake_cells} with both formula AND value wrong"
            )

            total_cells += diff_cells
            total_matches += diff_cells - mistake_cells

            # Store masks for coloring
            diff_masks[sheet_name] = diff_mask
            mistake_masks[sheet_name] = mistakes_mask

    # Close workbooks
    input_workbook.close()
    golden_workbook.close()
    agent_workbook.close()

    if total_cells == 0:
        logger.warning(
            "No detected diffs between input and golden! Task cannot be verified."
        )
        return None

    score = total_matches / total_cells
    logger.debug(
        f"{total_cells} cells compared, score: {score:.3f} "
        f"({total_cells - total_matches} cells have both formula AND value wrong)"
    )

    # Apply coloring if requested
    if color_output:
        try:
            output_dir = os.path.dirname(agent_path)
            colored_path = os.path.join(output_dir, "output_colored_root_cause.xlsx")
            apply_coloring(agent_path, colored_path, diff_masks, mistake_masks)
            logger.debug(f"Colored output saved to: {colored_path}")
        except Exception as e:
            logger.error(f"Error applying coloring to {agent_path}: {e}")

    return score
