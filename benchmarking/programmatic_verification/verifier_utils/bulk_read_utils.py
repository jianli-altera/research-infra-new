"""
Shared utilities for bulk reading cells from WorkbookProxy.

This module provides optimized functions for reading cells from workbooks
using bulk operations to minimize performance overhead.
"""

import logging
from typing import TYPE_CHECKING, Optional, Set, Tuple

from openpyxl.utils import get_column_letter

# Avoid circular import by importing only for type checking
if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


def bulk_read_sheet_cells(
    workbook_proxy,  # Type: WorkbookProxy
    sheet_name: str,
    bounds: Optional[Tuple[int, int, int, int]] = None,
    filter_coords: Optional[Set[Tuple[int, int]]] = None,
):  # Returns List[Cell]
    """
    Bulk read cells from a single sheet with optional bounds and filtering.

    Args:
        workbook_proxy: WorkbookProxy containing value and formula workbooks
        sheet_name: Name of the sheet to read from
        bounds: Optional (min_row, max_row, min_col, max_col) to limit reading area
        filter_coords: Optional set of (row, col) tuples to filter results to

    Returns:
        List of Cell objects for non-empty cells (or filtered cells if specified)

    Example:
        # Read all cells from a sheet
        cells = bulk_read_sheet_cells(workbook, "Sheet1")

        # Read only cells in a specific range
        cells = bulk_read_sheet_cells(workbook, "Sheet1", bounds=(1, 10, 1, 5))

        # Read only specific cells
        cells = bulk_read_sheet_cells(workbook, "Sheet1", filter_coords={(1, 1), (2, 3)})
    """
    # Import Cell here to avoid circular import
    from benchmarking.programmatic_verification.workbook_proxy import Cell

    if sheet_name not in workbook_proxy.value_wb.sheetnames:
        logger.warning(f"Sheet '{sheet_name}' not found in workbook")
        return []

    formula_sheet = workbook_proxy.formula_wb[sheet_name]
    value_sheet = workbook_proxy.value_wb[sheet_name]

    # Determine reading bounds
    if bounds:
        min_row, max_row, min_col, max_col = bounds
    else:
        min_row = value_sheet.min_row
        max_row = value_sheet.max_row
        min_col = value_sheet.min_column
        max_col = value_sheet.max_column

    logger.debug(
        f"Reading cells from sheet '{sheet_name}': rows {min_row}-{max_row}, cols {min_col}-{max_col}"
    )

    # Bulk read values and formulas
    value_data = list(
        value_sheet.iter_rows(
            min_row=min_row,
            max_row=max_row,
            min_col=min_col,
            max_col=max_col,
            values_only=True,
        )
    )

    formula_data = list(
        formula_sheet.iter_rows(
            min_row=min_row,
            max_row=max_row,
            min_col=min_col,
            max_col=max_col,
            values_only=True,
        )
    )

    # Process cells
    cells = []
    for row_idx, (value_row, formula_row) in enumerate(
        zip(value_data, formula_data), start=min_row
    ):
        for col_idx, (value, formula) in enumerate(
            zip(value_row, formula_row), start=min_col
        ):
            # Skip if filtering is enabled and this cell isn't requested
            if filter_coords and (row_idx, col_idx) not in filter_coords:
                continue

            # Skip empty cells unless specifically requested
            if value is None and not filter_coords:
                continue

            # Check for formula
            formula_str = None
            if formula and isinstance(formula, str) and formula.startswith("="):
                formula_str = formula

            # Create coordinate
            coordinate = f"{get_column_letter(col_idx)}{row_idx}"

            cells.append(
                Cell(
                    value=value,
                    formula=formula_str,
                    row=row_idx,
                    column=col_idx,
                    coordinate=coordinate,
                    sheet_name=sheet_name,
                )
            )

    return cells


def create_empty_cell(sheet_name: str, row: int, column: int):  # Returns Cell
    """
    Create an empty Cell object with the given coordinates.

    Args:
        sheet_name: Name of the sheet
        row: Row number (1-indexed)
        column: Column number (1-indexed)

    Returns:
        Cell object with None values
    """
    # Import Cell here to avoid circular import
    from benchmarking.programmatic_verification.workbook_proxy import Cell

    coordinate = f"{get_column_letter(column)}{row}"
    return Cell(
        value=None,
        formula=None,
        row=row,
        column=column,
        coordinate=coordinate,
        sheet_name=sheet_name,
    )
