"""
Fast batch cell reading from WorkbookProxy by addresses.

This module provides optimized functions for reading multiple cells from a workbook
by their addresses. It groups cells by sheet and uses bulk reading operations
to minimize the performance overhead of individual cell access in openpyxl.
"""

import logging
from collections import defaultdict
from typing import Dict, List, Tuple

from benchmarking.programmatic_verification.workbook_proxy import Cell, WorkbookProxy

from .bulk_read_utils import bulk_read_sheet_cells, create_empty_cell
from .excel_address_utils import parse_excel_address

logger = logging.getLogger(__name__)


def _parse_and_normalize_addresses(
    workbook_proxy: WorkbookProxy, addresses: List[str]
) -> Dict[str, Tuple[str, int, int]]:
    """
    Parse addresses and normalize them to include sheet names.

    Args:
        workbook_proxy: WorkbookProxy to get active sheet name from
        addresses: List of addresses in 'SheetName!A1' or 'A1' format


    Returns:
        Dictionary mapping normalized addresses to (sheet_name, row, column) tuples
    """
    normalized = {}

    for address in addresses:
        parsed = parse_excel_address(address)

        # Use active sheet if no sheet name provided
        if parsed.sheet_name is None:
            sheet_name = workbook_proxy.formula_wb.active.title
            full_address = f"{sheet_name}!{address}"
        else:
            sheet_name = parsed.sheet_name
            full_address = address

        normalized[full_address] = (sheet_name, parsed.row, parsed.column)

    return normalized


def _group_addresses_by_sheet(
    normalized_addresses: Dict[str, Tuple[str, int, int]],
) -> Dict[str, List[Tuple[str, int, int]]]:
    """
    Group normalized addresses by sheet name.

    Args:
        normalized_addresses: Dictionary of address -> (sheet_name, row, column)

    Returns:
        Dictionary of sheet_name -> [(address, row, column)]
    """
    sheet_groups = defaultdict(list)

    for address, (sheet_name, row, col) in normalized_addresses.items():
        sheet_groups[sheet_name].append((address, row, col))

    return sheet_groups


def _calculate_bounds(
    cells_info: List[Tuple[str, int, int]],
) -> Tuple[int, int, int, int]:
    """
    Calculate the bounding box for a list of cells.

    Args:
        cells_info: List of (address, row, column) tuples

    Returns:
        Tuple of (min_row, max_row, min_col, max_col)
    """
    rows = [row for _, row, _ in cells_info]
    cols = [col for _, _, col in cells_info]
    return min(rows), max(rows), min(cols), max(cols)


def get_cells_by_address_fast(
    workbook_proxy: WorkbookProxy, addresses: List[str]
) -> List[Cell]:
    """
    Fast batch reading of cells from a WorkbookProxy using their addresses.

    This function optimizes performance by:
    1. Grouping addresses by sheet name
    2. For each sheet, determining the bounding box of cells to read
    3. Using bulk iter_rows operations to read all cells in the bounding box
    4. Filtering to return only the requested cells

    Args:
        workbook_proxy: WorkbookProxy containing value and formula workbooks
        addresses: List of cell addresses in 'SheetName!A1' or 'A1' format

    Returns:
        List of Cell objects for the requested addresses, in the same order as input

    Example:
        >>> cells = get_cells_by_address_fast(workbook, ['Sheet1!A1', 'Sheet1!B2', 'Sheet2!C3'])
    """
    if not addresses:
        return []

    # Parse and normalize all addresses
    normalized_addresses = _parse_and_normalize_addresses(workbook_proxy, addresses)

    # Group by sheet
    sheet_groups = _group_addresses_by_sheet(normalized_addresses)

    # Process each sheet and collect results
    result_cells = {}

    for sheet_name, cells_info in sheet_groups.items():
        if sheet_name not in workbook_proxy.formula_wb.sheetnames:
            logger.warning(f"Sheet '{sheet_name}' not found in workbook")
            # Create empty cells for missing sheet
            for address, row, col in cells_info:
                result_cells[address] = create_empty_cell(sheet_name, row, col)
            continue

        # Calculate bounds and create filter set
        bounds = _calculate_bounds(cells_info)
        requested_coords = {(row, col) for _, row, col in cells_info}

        # Bulk read with filtering
        sheet_cells = bulk_read_sheet_cells(
            workbook_proxy, sheet_name, bounds=bounds, filter_coords=requested_coords
        )

        # Map cells by coordinates for quick lookup
        cells_by_coord = {(cell.row, cell.column): cell for cell in sheet_cells}

        # Store results by address
        for address, row, col in cells_info:
            if (row, col) in cells_by_coord:
                result_cells[address] = cells_by_coord[(row, col)]
            else:
                # Cell was empty or not found
                result_cells[address] = create_empty_cell(sheet_name, row, col)

    # Return cells in the same order as input addresses
    ordered_results = []
    for address in addresses:
        # Get the normalized address
        if "!" not in address and workbook_proxy.formula_wb.active:
            full_address = f"{workbook_proxy.formula_wb.active.title}!{address}"
        else:
            full_address = address

        if full_address in result_cells:
            ordered_results.append(result_cells[full_address])
        else:
            # This shouldn't happen, but handle gracefully
            logger.error(f"Cell not found in results: {address}")
            sheet_name, row, col = normalized_addresses.get(full_address, (None, 1, 1))
            ordered_results.append(
                create_empty_cell(
                    sheet_name or workbook_proxy.formula_wb.active.title, row, col
                )
            )

    return ordered_results
