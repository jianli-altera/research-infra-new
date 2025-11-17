#!/usr/bin/env python3
"""SpreadsheetBench-specific verifier with binary scoring.

**USE THIS VERIFIER FOR:**
- SpreadsheetBench dataset evaluation
- Binary correctness scoring (1.0 = all correct, 0.0 = any errors)
- Tasks with conditional formatting (colors matter)
- Exact value matching with SpreadsheetBench transformations

**WHEN NOT TO USE:**
- Training data generation (use verifier_accuracy.py instead)
- Tasks requiring partial credit scoring
- General verification where numeric tolerance is acceptable

This verifier wraps the comparison logic from the SpreadsheetBench benchmark.
It compares:
1. Cell values (with type-aware transformations)
2. Fill colors (for conditional formatting tasks)
3. Font colors (for conditional formatting tasks)

Returns 1.0 if all comparisons pass, 0.0 otherwise.
"""

import datetime
import logging
import os

import numpy as np
import openpyxl

from data.src.core.verification.verifier_utils.openpyxl_utils import apply_coloring
from data.src.core.verification.verifier_utils.spreadjs_to_ooxml import ensure_ooxml_compliance

logger = logging.getLogger(__name__)


def datetime_to_float(dt: datetime.datetime) -> float:
    """Convert datetime to Excel float representation."""
    excel_start_date = datetime.datetime(1899, 12, 30)
    delta = dt - excel_start_date
    return delta.days + delta.seconds / 86400.0


def transform_value(v):
    """Transform value for comparison (follows SpreadsheetBench logic)."""
    if isinstance(v, (int, float)):
        v = round(float(v), 2)
    elif isinstance(v, datetime.time):
        v = str(v)[:-3]
    elif isinstance(v, datetime.datetime):
        v = round(datetime_to_float(v), 0)
    elif isinstance(v, str):
        try:
            v = round(float(v), 2)
        except ValueError:
            pass
    return v


def compare_cell_value(v1, v2) -> bool:
    """Compare two cell values using SpreadsheetBench logic."""
    v1 = transform_value(v1)
    v2 = transform_value(v2)
    if (v1 == "" and v2 is None) or (v1 is None and v2 == ""):
        return True
    if (v1 == "" and v2 == "") or (v1 is None and v2 is None):
        return True
    if type(v1) is not type(v2):
        return False
    return v1 == v2


# BUG FIX: Color comparison bugfix for SpreadJS import/export round-trip.
# - Alpha channel is unreliable (can be 00 or FF for same color)
# - color.rgb can return various types: openpyxl objects, None, "00000000", "FF000000"
# - We normalize to "00000000" default and compare only last 6 chars (RGB values)


def _get_color_rgb(color) -> str:
    """Extract RGB value from color object, defaulting to '00000000' if not a string."""
    if color and isinstance(color.rgb, str):
        return color.rgb
    return "00000000"


def _compare_colors(color1, color2) -> bool:
    """Compare two colors using only last 6 characters (RGB), ignoring alpha channel."""
    rgb1 = _get_color_rgb(color1)
    rgb2 = _get_color_rgb(color2)
    return rgb1[-6:] == rgb2[-6:]


def compare_fill_color(fill1, fill2) -> bool:
    """Compare fill colors between two cells."""
    return _compare_colors(fill1.fgColor, fill2.fgColor) and _compare_colors(
        fill1.bgColor, fill2.bgColor
    )


def compare_font_color(font_gt, font_proc) -> bool:
    """Compare font colors between two cells."""
    return _compare_colors(font_gt.color, font_proc.color)


def col_num2name(n: int) -> str:
    """Convert a column number to an Excel column name."""
    name = ""
    while n > 0:
        n, remainder = divmod(n - 1, 26)
        name = chr(65 + remainder) + name
    return name


def col_name2num(name: str) -> int:
    """Convert an Excel column name to a column number."""
    num = 0
    for c in name:
        num = num * 26 + (ord(c) - ord("A") + 1)
    return num


def parse_cell_range(range_str: str) -> tuple[tuple[int, int], tuple[int, int]]:
    """Parse a range string like 'A1:AB12'."""
    start_cell, end_cell = range_str.split(":")
    start_col, start_row = "", ""
    for char in start_cell:
        if char.isdigit():
            start_row += char
        else:
            start_col += char

    end_col, end_row = "", ""
    for char in end_cell:
        if char.isdigit():
            end_row += char
        else:
            end_col += char

    return (col_name2num(start_col), int(start_row)), (
        col_name2num(end_col),
        int(end_row),
    )


def generate_cell_names(range_str: str) -> list[str]:
    """Generate a list of all cell names in the specified range."""
    if ":" not in range_str:
        return [range_str]
    (start_col, start_row), (end_col, end_row) = parse_cell_range(range_str)
    columns = [col_num2name(i) for i in range(start_col, end_col + 1)]
    cell_names = [f"{col}{row}" for col in columns for row in range(start_row, end_row + 1)]
    return cell_names


def cell_level_compare(
    wb_gt, wb_proc, sheet_name: str, cell_range: str, is_CF: bool
) -> tuple[np.ndarray, np.ndarray]:
    """
    Compare cells in a specific range between two workbooks.

    Returns:
        Tuple of (diff_mask, mistake_mask)
        - diff_mask: Boolean array starting from A1, with 1s for cells to check
        - mistake_mask: Boolean array starting from A1, with 1s for cells that differ (subset of diff_mask)
    """
    if sheet_name not in wb_proc:
        logger.warning(
            f"Sheet '{sheet_name}' not found in agent workbook. Available: {wb_proc.sheetnames}"
        )
        return np.array([]), np.array([])

    ws_gt = wb_gt[sheet_name]
    ws_proc = wb_proc[sheet_name]

    cell_names = generate_cell_names(cell_range)

    # Parse range to get coordinates
    if ":" in cell_range:
        (start_col, start_row), (end_col, end_row) = parse_cell_range(cell_range)
    else:
        # Single cell
        col_name = cell_range.rstrip("0123456789")
        start_col = end_col = col_name2num(col_name)
        start_row = end_row = int(cell_range.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))

    # Determine sheet dimensions (max row and column in the range)
    sheet_rows = end_row
    sheet_cols = end_col

    # Initialize masks for entire sheet (starting from A1)
    diff_mask = np.zeros((sheet_rows, sheet_cols), dtype=bool)
    mistake_mask = np.zeros((sheet_rows, sheet_cols), dtype=bool)

    # Mark all cells in the range as "diff" (cells to check) - vectorized
    # Convert to 0-indexed
    row_start = start_row - 1
    row_end = end_row
    col_start = start_col - 1
    col_end = end_col
    diff_mask[row_start:row_end, col_start:col_end] = True

    # Check each cell for mistakes
    for cell_name in cell_names:
        cell_gt = ws_gt[cell_name]
        cell_proc = ws_proc[cell_name]

        # Check for mistakes
        has_mistake = False
        if not compare_cell_value(cell_gt.value, cell_proc.value):
            has_mistake = True
            # print(f"{sheet_name}!{cell_name} has mistake: {cell_gt.value} != {cell_proc.value}")

        if is_CF:
            if not compare_fill_color(cell_gt.fill, cell_proc.fill):
                has_mistake = True
            if not compare_font_color(cell_gt.font, cell_proc.font):
                has_mistake = True

        if has_mistake:
            # Get cell coordinates (1-indexed) and convert to 0-indexed
            arr_row = cell_gt.row - 1
            arr_col = cell_gt.column - 1
            mistake_mask[arr_row, arr_col] = True
    return diff_mask, mistake_mask


def compare_workbooks(
    golden_path: str,
    agent_path: str,
    answer_position: str,
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """
    Compare workbooks using SpreadsheetBench methodology.

    Args:
        golden_path: Path to golden/expected output workbook
        agent_path: Path to agent's output workbook
        answer_position: Cell range to compare (e.g., "Sheet1!A1:B10" or "A1:B10")

    Returns:
        Tuple of (diff_masks, mistake_masks)
        - diff_masks: Dict mapping sheet names to boolean masks of cells to check
        - mistake_masks: Dict mapping sheet names to boolean masks of cells that differ
    """
    if not os.path.exists(agent_path):
        return {}, {}

    # Ensure OOXML compliance for both files
    golden_path = ensure_ooxml_compliance(golden_path)
    agent_path = ensure_ooxml_compliance(agent_path)

    # Detect if this is a conditional formatting task
    is_CF = "CF" in agent_path

    try:
        wb_gt = openpyxl.load_workbook(filename=golden_path, data_only=True)
        wb_proc = openpyxl.load_workbook(filename=agent_path, data_only=True)
    except Exception as e:
        logger.error(f"Error loading workbooks: {e}")
        return {}, {}

    diff_masks: dict[str, np.ndarray] = {}
    mistake_masks: dict[str, np.ndarray] = {}

    # Parse answer position - can be comma-separated ranges
    sheet_cell_ranges = answer_position.split(",")
    for sheet_cell_range in sheet_cell_ranges:
        if "!" in sheet_cell_range:
            sheet_name, cell_range = sheet_cell_range.split("!")
            # NOTE: THIS IS A BUGFIX FOR A SPREADSHEETBENCH EVALUATION BUG
            # Remove quotes from sheet name and cell range when present
            sheet_name = sheet_name.lstrip("'").rstrip("'")
            cell_range = cell_range.lstrip("'").rstrip("'")
        else:
            # No sheet specified - use first sheet and don't strip quotes from cell range
            sheet_name = wb_gt.sheetnames[0]
            cell_range = sheet_cell_range.lstrip("'").rstrip("'")

        # NOTE: THIS IS A BUGFIX FOR A SPREADSHEETBENCH EVALUATION BUG
        # BEFORE IT WAS ONLY GETTING THE LAST RANGE FOR MULTIPLE ANSWER POSITIONS
        # NOW IT IS GETTING ALL THE RANGES FOR MULTIPLE ANSWER POSITIONS
        # THIS ACCOUNTS FOR ~30 TASKS
        diff_mask, mistake_mask = cell_level_compare(wb_gt, wb_proc, sheet_name, cell_range, is_CF)

        if diff_mask.size > 0:
            # Combine masks for the same sheet if it appears multiple times
            if sheet_name in diff_masks:
                # Helper to pad mask to target shape
                def pad_mask(mask: np.ndarray, target_shape: tuple) -> np.ndarray:
                    if mask.shape == target_shape:
                        return mask
                    padded = np.zeros(target_shape, dtype=bool)
                    padded[: mask.shape[0], : mask.shape[1]] = mask
                    return padded

                existing_diff = diff_masks[sheet_name]
                existing_mistake = mistake_masks[sheet_name]

                # Determine maximum dimensions
                max_shape = (
                    max(existing_diff.shape[0], diff_mask.shape[0]),
                    max(existing_diff.shape[1], diff_mask.shape[1]),
                )

                # Pad all masks to max dimensions and combine
                diff_masks[sheet_name] = np.logical_or(
                    pad_mask(existing_diff, max_shape), pad_mask(diff_mask, max_shape)
                )
                mistake_masks[sheet_name] = np.logical_or(
                    pad_mask(existing_mistake, max_shape),
                    pad_mask(mistake_mask, max_shape),
                )
            else:
                diff_masks[sheet_name] = diff_mask
                mistake_masks[sheet_name] = mistake_mask

    return diff_masks, mistake_masks


def verify_binary(
    input_path: str,
    golden_path: str,
    agent_path: str,
    task_metadata: dict | None = None,
    color_output: bool = False,
) -> float | None:
    """
    SpreadsheetBench verifier wrapper.

    Args:
        input_path: Path to input workbook (not used in SpreadsheetBench, but kept for consistency)
        golden_path: Path to golden/expected output workbook
        agent_path: Path to agent's output workbook
        task_metadata: Task metadata dict containing 'answer_position' and optionally 'answer_sheet'
                      If not provided, defaults to checking cell A1
        color_output: If True, save a colored version as 'output_colored_spreadsheetbench.xlsx'
                     Green borders = cells to check, Yellow highlight = mistake cells

    Returns:
        Score as int: 1 if all cells match, 0 if any mistakes, None if task cannot be verified
        None indicates no cells could be compared (missing sheets, invalid ranges, etc.)
    """
    # Extract answer_position from task_metadata
    if task_metadata and "answer_position" in task_metadata:
        answer_position = task_metadata["answer_position"]
        # If answer_sheet is provided and answer_position doesn't already have sheet name
        if "answer_sheet" in task_metadata and "!" not in answer_position:
            answer_sheet = task_metadata["answer_sheet"]
            answer_position = f"{answer_sheet}!{answer_position}"
    else:
        answer_position = "A1"

    diff_masks, mistake_masks = compare_workbooks(golden_path, agent_path, answer_position)

    if not diff_masks:
        logger.debug(f"No diff masks found for task: {input_path}. Task cannot be verified.")
        return None

    # Binary scoring: any mistake = 0.0
    if mistake_masks:
        total_mistakes = sum(mask.sum() for mask in mistake_masks.values())
        score = 0 if total_mistakes > 0 else 1
    else:
        score = 1
    # Apply coloring if requested
    if color_output and diff_masks:
        output_dir = os.path.dirname(agent_path)
        colored_path = os.path.join(output_dir, "output_colored_spreadsheetbench.xlsx")
        apply_coloring(agent_path, colored_path, diff_masks, mistake_masks)
    return score


if __name__ == "__main__":
    import json

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Example usage with dataset.json
    dataset_path = "src/core/verification/spreadsheetbench_dataset.json"
    with open(dataset_path) as f:
        dataset = json.load(f)

    dataset = {str(task["id"]): task for task in dataset}
    # Test with first task
    task_id = "556-37"
    task = f"spreadsheet_bench_{task_id}"
    task_metadata = dataset[task_id]

    task_dir = "evals/all_tasks"
    output_dir = "evals/benchmark_20251002_000933_6a5065df"

    golden = os.path.join(task_dir, f"{task}/golden.xlsx")
    agent = os.path.join(output_dir, f"{task}_run_1/output.xlsx")

    score = verify_binary(
        input_path="",  # Not used
        golden_path=golden,
        agent_path=agent,
        task_metadata=task_metadata,
        color_output=True,
    )

    logger.info(f"Task {task_id}: Score = {score}")
