"""
Calculate the difference between the input and golden workbooks.
"""

import logging
from typing import List

from benchmarking.programmatic_verification.verifier_utils import (
    compare_workbook_cell_addresses,
    dedupe_cells_by_coordinate,
)
from benchmarking.programmatic_verification.verifier_utils.all_workbook_cells import (
    get_all_used_cells,
)
from benchmarking.programmatic_verification.verifier_utils.compare_cell_utils import (
    exact_value_score,
)
from benchmarking.programmatic_verification.workbook_proxy import WorkbookProxy

logger = logging.getLogger(__name__)


def calc_input_golden_diff(
    input_workbook: WorkbookProxy, golden_workbook: WorkbookProxy
) -> List[str]:
    # Get all cells from golden workbook
    golden_cells = get_all_used_cells(golden_workbook)

    # Get all cells from input workbook
    input_cells = get_all_used_cells(input_workbook)

    logger.info(f"Golden cells: {len(golden_cells)}")
    logger.info(f"Input cells: {len(input_cells)}")

    # Combine cells from both workbooks
    all_cells = golden_cells.copy()
    logger.info("Copied complete")
    all_cells.extend(input_cells)
    logger.info("Extend complete")

    logger.info(f"All cells: {len(all_cells)}")

    # Dedupe cells by coordinate to avoid checking the same cell multiple times
    deduped_cells = dedupe_cells_by_coordinate(all_cells)
    logger.info(
        f"Cells before/after deduplication: {len(all_cells)}/{len(deduped_cells)}"
    )

    # Extract formatted cell addresses (sheet_name!coordinate)
    cell_addresses = []
    for cell in deduped_cells:
        # Format as sheet_name!coordinate (e.g., "Sheet1!A1")
        cell_address = f"{cell.sheet_name}!{cell.coordinate}"
        cell_addresses.append(cell_address)

    # calculate the diff
    result = compare_workbook_cell_addresses(
        workbook1=golden_workbook,
        workbook2=input_workbook,
        cell_addresses=cell_addresses,
        comparator=exact_value_score,
    )

    # Extract addresses of imperfect cells
    imperfect_addresses = []
    for imperfect_cell in result.imperfect_cells:
        imperfect_addresses.append(imperfect_cell.cell_address)

    logger.info(f"Found {len(imperfect_addresses)} cells with differences")

    return imperfect_addresses
