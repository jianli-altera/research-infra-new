"""Compare arbitrary lists of Excel cells using custom comparators."""

from typing import List, Optional

from benchmarking.programmatic_verification.verifier_utils.compare_cell_utils import (
    exact_value_score,
)
from benchmarking.programmatic_verification.verifier_utils.compare_types import (
    ComparatorFunction,
    CompareResult,
)
from benchmarking.programmatic_verification.verifier_utils.get_cells_by_address_fast import (
    get_cells_by_address_fast,
)
from benchmarking.programmatic_verification.workbook_proxy import Cell, WorkbookProxy


def compare_cell_list(
    cells1: List[Cell],
    cells2: List[Cell],
    comparator: Optional[ComparatorFunction] = None,
) -> CompareResult:
    """
    Compare two lists of cells.

    Args:
        cells1: Expected cells
        cells2: Actual cells
        comparator: Custom comparator (default: exact_value_score)

    Returns:
        CompareResult with mismatch details
    """
    if comparator is None:
        comparator = exact_value_score

    result = CompareResult()

    if len(cells1) != len(cells2):
        raise ValueError(
            f"Cell list dimensions don't match: {len(cells1)} vs {len(cells2)}"
        )

    for idx, (cell1, cell2) in enumerate(zip(cells1, cells2)):
        score = comparator(cell1, cell2)
        result.total_cells += 1
        result.total_score += score if score is not None else 0.0

        if score is None or score < 1.0:
            # For cell lists, construct cell address or use index as string
            if hasattr(cell1, "address"):
                cell_address = cell1.address
            elif hasattr(cell1, "sheet_name") and hasattr(cell1, "coordinate"):
                cell_address = f"{cell1.sheet_name}!{cell1.coordinate}"
            else:
                # Fall back to index if no address info available
                cell_address = f"index:{idx}"
            result.add_imperfect_cell(
                score=score if score is not None else 0.0, cell_address=cell_address
            )

    if result.total_cells > 0:
        result.normalized_score = result.total_score / result.total_cells

    return result


def compare_workbook_cell_addresses(
    workbook1: WorkbookProxy,
    workbook2: WorkbookProxy,
    cell_addresses: List[str],
    comparator: Optional[ComparatorFunction] = None,
) -> CompareResult:
    """Compare specific cell addresses between two workbooks."""
    # Use fast batch reading for both workbooks
    cells1 = get_cells_by_address_fast(workbook1, cell_addresses)
    cells2 = get_cells_by_address_fast(workbook2, cell_addresses)

    return compare_cell_list(cells1, cells2, comparator)
