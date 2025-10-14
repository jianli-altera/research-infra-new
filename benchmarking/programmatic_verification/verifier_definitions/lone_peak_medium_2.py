#!/usr/bin/env python3
"""
Verifier function for lone_peak_medium_2.

This test verifies that the agent correctly transforms an empty template
into a functional sales summary report with SUMIFS formulas.

Expected changes:
- Sheet "5.8": No changes (remains identical with 22,398 rows)
- Sheet "5.2": Range C9:N125 populated with SUMIFS formulas and values
  - 10 customer data ranges with monthly sales data
"""

import logging

from openpyxl import Workbook
from openpyxl.cell.cell import Cell
from benchmarking.programmatic_verification.verifier_utils import (
    compare_workbook_ranges,
    formula_presence_score,
    numeric_score,
)

# Setup logging
logger = logging.getLogger(__name__)


# Customer data ranges that should be populated in the golden file
CUSTOMER_RANGES = [
    "5.2!C9:N17",  # Customer 1 monthly sales data
    "5.2!C21:N29",  # Customer 2 monthly sales data
    "5.2!C33:N41",  # Customer 3 monthly sales data
    "5.2!C45:N53",  # Customer 4 monthly sales data
    "5.2!C57:N65",  # Customer 5 monthly sales data
    "5.2!C69:N77",  # Customer 6 monthly sales data
    "5.2!C81:N89",  # Customer 7 monthly sales data
    "5.2!C93:N101",  # Customer 8 monthly sales data
    "5.2!C105:N113",  # Customer 9 monthly sales data
    "5.2!C117:N125",  # Customer 10 monthly sales data
]


def verify(
    input_workbook: Workbook, golden_workbook: Workbook, agent_workbook: Workbook
) -> float:
    def comparator(golden_cell: Cell, agent_cell: Cell) -> float:
        # Check if formula presence matches
        formula_score_val = formula_presence_score(golden_cell, agent_cell)

        # Check if numeric values match (with tolerance)
        numeric_score_val = numeric_score(
            golden_cell, agent_cell, 0.1
        )  # 10 cents tolerance

        if numeric_score_val < 1.0:
            logger.debug(
                f"Inconsistent values at {agent_cell.coordinate}: agent={agent_cell.value}, golden={golden_cell.value}"
            )

        # Weigh the formula score higher because it's more important
        return (formula_score_val * 2.0 + numeric_score_val) / 3.0

    total_cells = 0
    total_score = 0

    for range_str in CUSTOMER_RANGES:
        result = compare_workbook_ranges(
            golden_workbook, agent_workbook, range_str, comparator
        )

        total_score += result.total_score
        total_cells += result.total_cells

    # simple formula - num correct cells / total cells
    return (total_score / total_cells) * 10.0
