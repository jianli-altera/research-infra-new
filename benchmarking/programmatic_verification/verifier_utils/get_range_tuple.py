"""
Helper function to extract cell values from a WorkbookProxy using native range access.
"""

from typing import Tuple

from benchmarking.programmatic_verification.verifier_utils.excel_address_utils import (
    parse_excel_range,
)
from benchmarking.programmatic_verification.workbook_proxy import Cell, WorkbookProxy


def get_range_tuple(
    workbook_proxy: WorkbookProxy, range_str: str
) -> Tuple[Tuple[Cell, ...], ...]:
    """
    Extract cells from a range in a WorkbookProxy, creating ExtendedCell objects
    that contain both formulas and values.

    Args:
        workbook_proxy: A WorkbookProxy object containing both formula and value workbooks
        range_str: Excel range string (e.g., 'A1:B10' or 'Sheet1!A1:B10')

    Returns:
        Tuple of tuples of ExtendedCell objects (rows x columns)
    """
    # Parse the range using excel_address_utils
    range_info = parse_excel_range(range_str)

    # Get the worksheets from both workbooks
    formula_ws = (
        workbook_proxy.formula_wb[range_info.sheet_name]
        if range_info.sheet_name
        else workbook_proxy.formula_wb.active
    )
    value_ws = (
        workbook_proxy.value_wb[range_info.sheet_name]
        if range_info.sheet_name
        else workbook_proxy.value_wb.active
    )

    # Remove the sheet name from the range string
    sheet_range_str = range_str.split("!").pop()

    # Get cells from both worksheets
    formula_cells = formula_ws[sheet_range_str]
    value_cells = value_ws[sheet_range_str]

    # Build the result with ExtendedCell objects
    result = []
    for formula_row, value_row in zip(formula_cells, value_cells):
        extended_row = []
        for formula_cell, value_cell in zip(formula_row, value_row):
            # Create ExtendedCell with data from both sources
            extended_cell = Cell(
                value=value_cell.value,  # Get calculated value from value_wb
                formula=formula_cell.value
                if isinstance(formula_cell.value, str)
                and formula_cell.value.startswith("=")
                else None,  # Get formula from formula_wb
                row=formula_cell.row,
                column=formula_cell.column,
                coordinate=formula_cell.coordinate,
            )
            extended_row.append(extended_cell)
        result.append(tuple(extended_row))

    return tuple(result)
