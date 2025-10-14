"""Cell deduplication utilities."""

from typing import List

from benchmarking.programmatic_verification.workbook_proxy import Cell


def dedupe_cells_by_coordinate(cells: List[Cell]) -> List[Cell]:
    """
    Remove duplicate cells with same (sheet_name, coordinate).
    Keeps first occurrence.

    Args:
        cells: List of Cell objects

    Returns:
        List of unique cells by location
    """
    seen = set()
    deduped = []

    for cell in cells:
        key = (cell.sheet_name, cell.coordinate)
        if key not in seen:
            seen.add(key)
            deduped.append(cell)

    return deduped
