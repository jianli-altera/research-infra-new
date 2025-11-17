#!/usr/bin/env python3
"""Extraction utilities for SpreadsheetBench analysis outputs."""

import logging
from pathlib import Path

from openpyxl import load_workbook

from data.src.core.verification.verifier_utils.spreadjs_to_ooxml import (
    ensure_ooxml_compliance,
)

logger = logging.getLogger(__name__)


def extract_modified_query_from_analysis(analysis_xlsx_path: Path, task_name: str) -> str | None:
    """Extract modified query from Analysis sheet's NEW_QUERY cell.

    Args:
        analysis_xlsx_path: Path to the analysis output xlsx file
        task_name: Task name for logging

    Returns:
        Modified query string, or None if not found or error
    """
    try:
        # Ensure OOXML compliance first to avoid isReadOnly errors
        compliant_path = ensure_ooxml_compliance(str(analysis_xlsx_path))
        wb = load_workbook(compliant_path, data_only=True)

        if "Analysis" not in wb.sheetnames:
            logger.warning(f"[{task_name}] Analysis sheet not found in workbook")
            wb.close()
            return None

        sheet = wb["Analysis"]

        # Find "NEW_QUERY" or "New_Query" heading
        new_query_cell = None
        for row in sheet.iter_rows():
            for cell in row:
                cell_value = str(cell.value).strip() if cell.value else ""
                if (
                    cell_value.upper() == "NEW_QUERY"
                    or cell_value.replace("_", " ").upper() == "NEW QUERY"
                ):
                    new_query_cell = cell
                    break
            if new_query_cell:
                break

        if not new_query_cell:
            logger.warning(f"[{task_name}] NEW_QUERY heading not found in Analysis sheet")
            wb.close()
            return None

        # Check both cell below (row+1) and cell to the right (col+1)
        cell_below = sheet.cell(
            row=new_query_cell.row + 1,
            column=new_query_cell.column,
        ).value
        cell_right = sheet.cell(
            row=new_query_cell.row,
            column=new_query_cell.column + 1,
        ).value

        # Use whichever is non-empty (prefer cell_below if both are present)
        modified_query = cell_below if cell_below else cell_right

        wb.close()

        if not modified_query:
            logger.warning(f"[{task_name}] NEW_QUERY cell is empty")
            return None

        return str(modified_query).strip()

    except Exception as e:
        logger.error(f"[{task_name}] Failed to extract modified prompt: {e}")
        return None


def extract_annotations_from_analysis(analysis_xlsx_path: Path, task_name: str) -> str | None:
    """Extract all text from top 100 rows of Analysis sheet.

    Args:
        analysis_xlsx_path: Path to the analysis output xlsx file
        task_name: Task name for logging

    Returns:
        All non-empty cell text concatenated with newlines, or None if error
    """
    try:
        # Ensure OOXML compliance first to avoid isReadOnly errors
        compliant_path = ensure_ooxml_compliance(str(analysis_xlsx_path))
        wb = load_workbook(compliant_path, data_only=True)

        if "Analysis" not in wb.sheetnames:
            logger.warning(f"[{task_name}] Analysis sheet not found in workbook")
            wb.close()
            return None

        sheet = wb["Analysis"]

        # Extract all non-empty cell text from top 100 rows
        lines = []
        for row_idx in range(1, 101):  # Rows 1-100
            for cell in sheet[row_idx]:
                if cell.value:
                    lines.append(str(cell.value).strip())

        wb.close()

        if not lines:
            logger.warning(f"[{task_name}] No content found in Analysis sheet")
            return None

        return "\n\n\n".join(lines)

    except Exception as e:
        logger.error(f"[{task_name}] Failed to extract annotations: {e}")
        return None
