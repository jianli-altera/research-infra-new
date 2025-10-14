"""Compare Excel cell grids using custom comparators."""

from typing import Optional, Tuple

from benchmarking.programmatic_verification.verifier_utils.compare_cell_utils import (
    exact_value_score,
)
from benchmarking.programmatic_verification.verifier_utils.compare_types import (
    ComparatorFunction,
    CompareResult,
)
from benchmarking.programmatic_verification.verifier_utils.get_range_tuple import (
    get_range_tuple,
)
from benchmarking.programmatic_verification.workbook_proxy import Cell, WorkbookProxy


def compare_ranges(
    grid1: Tuple[Tuple[Cell, ...], ...],
    grid2: Tuple[Tuple[Cell, ...], ...],
    comparator: Optional[ComparatorFunction] = None,
) -> CompareResult:
    """
    Compare two grids of cells.

    Args:
        grid1: Expected grid
        grid2: Actual grid
        comparator: Custom comparator (default: exact_value_score)

    Returns:
        CompareResult with mismatch details
    """
    if comparator is None:
        comparator = exact_value_score

    result = CompareResult()

    if len(grid1) != len(grid2):
        raise ValueError(
            f"Grid dimensions don't match: {len(grid1)} rows vs {len(grid2)} rows"
        )

    for row_idx, (row1, row2) in enumerate(zip(grid1, grid2)):
        if len(row1) != len(row2):
            raise ValueError(
                f"Row {row_idx} dimensions don't match: {len(row1)} vs {len(row2)} columns"
            )

        for col_idx, (cell1, cell2) in enumerate(zip(row1, row2)):
            score = comparator(cell1, cell2)
            result.total_cells += 1
            result.total_score += score if score is not None else 0.0

            if score is None or score < 1.0:
                result.add_imperfect_cell(
                    score=score if score is not None else 0.0,
                    row=row_idx,
                    column=col_idx,
                )

    if result.total_cells > 0:
        result.normalized_score = result.total_score / result.total_cells

    return result


def compare_workbook_ranges(
    workbook1: WorkbookProxy,
    workbook2: WorkbookProxy,
    range_str: str,
    comparator: Optional[ComparatorFunction] = None,
) -> CompareResult:
    """Compare two ranges in two WorkbookProxy instances."""
    range1 = get_range_tuple(workbook1, range_str)
    range2 = get_range_tuple(workbook2, range_str)

    return compare_ranges(range1, range2, comparator)
