"""
Helper function to extract all used cells from a WorkbookProxy.
"""

import logging
from typing import List

from benchmarking.programmatic_verification.workbook_proxy import Cell, WorkbookProxy

from .bulk_read_utils import bulk_read_sheet_cells

logger = logging.getLogger(__name__)


def get_all_used_cells(workbook_proxy: WorkbookProxy) -> List[Cell]:
    """
    Ultra-fast version using values_only for bulk reading.
    Best for large workbooks where performance is critical.

    Args:
        workbook_proxy: WorkbookProxy containing value and formula workbooks

    Returns:
        List of Cell objects for all non-empty cells in the workbook
    """
    all_cells = []

    for sheet_name in workbook_proxy.value_wb.sheetnames:
        value_sheet = workbook_proxy.value_wb[sheet_name]
        logger.info(
            f"Fast-processing sheet '{sheet_name}': {value_sheet.max_row}x{value_sheet.max_column}"
        )

        # Use the shared bulk read utility (no bounds or filtering)
        sheet_cells = bulk_read_sheet_cells(workbook_proxy, sheet_name)

        all_cells.extend(sheet_cells)
        logger.info(f"  Found {len(sheet_cells)} non-empty cells in '{sheet_name}'")

    return all_cells
