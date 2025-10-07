"""Excel utility functions for parsing ranges and addresses."""

import logging
import re
from typing import Optional, Tuple

from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Regex patterns
SHEET_PATTERN = re.compile(r"^(?:'([^']+)'|([^!]+))!(.+)$")
CELL_PATTERN = re.compile(r"^(\$?)([A-Za-z]+)(\$?)(\d+)$")


class CellAddress(BaseModel):
    """Represents a parsed Excel cell address."""

    sheet_name: Optional[str] = None
    row: int
    column: int


class CellRange(BaseModel):
    """Represents a parsed Excel cell range."""

    sheet_name: Optional[str] = None
    start_row: int
    end_row: int
    start_column: int
    end_column: int


def column_letter_to_number(column: str) -> int:
    """
    Convert Excel column letter(s) to number (1-based).

    Args:
        column: Column letter(s) like 'A', 'B', 'AA', 'XFD'

    Returns:
        Column number (1-based), e.g., 'A'->1, 'B'->2, 'Z'->26, 'AA'->27
    """
    result = 0
    for char in column.upper():
        result = result * 26 + (ord(char) - ord("A") + 1)
    return result


def column_number_to_letter(column: int) -> str:
    """
    Convert column number to Excel column letter(s).

    Args:
        column: Column number (0-based), e.g., 0->A, 1->B, 25->Z, 26->AA

    Returns:
        Column letter(s) like 'A', 'B', 'AA', 'XFD'
    """
    result = ""
    # Convert 0-based to 1-based for Excel
    column = column + 1

    while column > 0:
        column -= 1
        result = chr(column % 26 + ord("A")) + result
        column //= 26

    return result


def coordinates_to_excel_address(
    row: int, col: int, sheet_name: Optional[str] = None
) -> str:
    """
    Convert row/column coordinates to Excel address format.

    Args:
        row: Row index (0-based)
        col: Column index (0-based)
        sheet_name: Optional sheet name

    Returns:
        Excel address like 'A1' or 'SheetName!A1'
    """
    # Convert 0-based indices to Excel format (1-based row, letter column)
    excel_row = row + 1
    excel_col = column_number_to_letter(col)

    cell_ref = f"{excel_col}{excel_row}"

    if sheet_name:
        # Handle sheet names with spaces or special characters
        if " " in sheet_name or "!" in sheet_name or "'" in sheet_name:
            return f"'{sheet_name}'!{cell_ref}"
        return f"{sheet_name}!{cell_ref}"

    return cell_ref


def _extract_sheet_and_reference(address: str) -> Tuple[Optional[str], str]:
    """Extract sheet name and cell reference from an address."""
    match = SHEET_PATTERN.match(address)
    if match:
        return match.group(1) or match.group(2), match.group(3)
    return None, address


def _parse_cell_reference(cell_ref: str) -> Tuple[int, int]:
    """Parse a cell reference into row and column numbers."""
    match = CELL_PATTERN.match(cell_ref)
    if not match:
        raise ValueError(f"Invalid cell reference: {cell_ref}")
    return int(match.group(4)), column_letter_to_number(match.group(2))


def parse_excel_address(address: str) -> CellAddress:
    """
    Parse an Excel cell address like 'A1' or 'Sheet1!A1'.

    Args:
        address: Excel cell address string

    Returns:
        CellAddress with sheet_name, row, and column
    """
    sheet_name, cell_ref = _extract_sheet_and_reference(address)
    row, column = _parse_cell_reference(cell_ref)

    return CellAddress(sheet_name=sheet_name, row=row, column=column)


def parse_excel_range(range_str: str) -> CellRange:
    """
    Parse an Excel range like 'A1:B10' or 'Sheet1!A1:B10'.

    Args:
        range_str: Excel range string

    Returns:
        CellRange with sheet_name and row/column bounds
    """
    # Single cell - treat as range with same start and end
    if ":" not in range_str:
        cell = parse_excel_address(range_str)
        return CellRange(
            sheet_name=cell.sheet_name,
            start_row=cell.row,
            end_row=cell.row,
            start_column=cell.column,
            end_column=cell.column,
        )

    sheet_name, range_part = _extract_sheet_and_reference(range_str)

    if ":" not in range_part:
        raise ValueError(f"Invalid range format: {range_str}")

    start_cell, end_cell = range_part.split(":", 1)
    start_row, start_column = _parse_cell_reference(start_cell)
    end_row, end_column = _parse_cell_reference(end_cell)

    return CellRange(
        sheet_name=sheet_name,
        start_row=start_row,
        end_row=end_row,
        start_column=start_column,
        end_column=end_column,
    )
