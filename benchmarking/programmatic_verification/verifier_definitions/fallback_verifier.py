#!/usr/bin/env python3
"""
Fallback verifier function for general workbook comparison.

This verifier compares cells that differ between the golden and input workbooks,
using numeric comparison with tolerance and formula presence checks.
"""

import logging

from benchmarking.programmatic_verification.verifier_utils import (
    compare_workbook_cell_addresses,
    equivalence_score,
    formula_presence_score,
    has_formula,
)
from benchmarking.programmatic_verification.verifier_utils.calc_input_golden_diff import (
    calc_input_golden_diff,
)
from benchmarking.programmatic_verification.workbook_proxy import WorkbookProxy

# Setup logging
logger = logging.getLogger(__name__)


def verify(
    input_workbook: WorkbookProxy,
    golden_workbook: WorkbookProxy,
    agent_workbook: WorkbookProxy,
) -> float:
    """
    Fallback verifier that compares cells that differ between golden and input workbooks.

    This verifier:
    1. Identifies cells that differ between golden and input workbooks
    2. Compares those differing cell addresses between golden and agent output
    3. Uses numeric comparison (with tolerance) and formula presence checking
    4. Weights formula cells as 33% formula presence + 67% value equivalence

    Args:
        input_workbook: Input workbook
        golden_workbook: Golden/expected output workbook
        agent_workbook: Agent's output workbook

    Returns:
        Score between 0.0 and 10.0
    """

    # Define comparator that combines formula checking and value equivalence
    def verification_comparator(golden_cell, agent_cell) -> float:
        """
        Combined comparator for formula cells and non-formula cells.

        For formula cells: combines formula presence check and rough equivalence
        For non-formula cells: uses only rough equivalence

        Args:
            golden_cell: Golden/expected cell
            agent_cell: Agent/actual cell

        Returns:
            Combined score between 0.0 and 1.0
        """
        # Check if the golden cell has a formula
        if has_formula(golden_cell):
            # For formula cells: combine formula presence and rough equivalence
            formula_score = formula_presence_score(golden_cell, agent_cell)
            equiv_score = equivalence_score(golden_cell, agent_cell)

            # Weight: 33% formula presence, 67% value equivalence
            return (formula_score + equiv_score * 2.0) / 3.0
        else:
            # For non-formula cells: just use rough equivalence
            return equivalence_score(golden_cell, agent_cell)

    cell_addresses = calc_input_golden_diff(input_workbook, golden_workbook)

    # Compare the workbooks using the cell addresses
    logger.info(f"Comparing {len(cell_addresses)} cells")
    result = compare_workbook_cell_addresses(
        workbook1=golden_workbook,
        workbook2=agent_workbook,
        cell_addresses=cell_addresses,
        comparator=verification_comparator,
    )

    # Log summary
    logger.info(
        f"Fallback verifier: {result.total_cells} cells compared, score: {result.normalized_score:.3f}"
    )

    # Return score scaled to 0-10 range
    return result.normalized_score * 10.0
