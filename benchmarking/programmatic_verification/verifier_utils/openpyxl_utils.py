#!/usr/bin/env python3
"""
OpenPyXL utility functions for Excel workbook manipulation and coloring.
"""

import logging
import os
import shutil
import tempfile
from typing import Dict

import numpy as np
from openpyxl import load_workbook
from openpyxl.styles import Border, PatternFill, Side
from benchmarking.programmatic_verification.spreadjs_to_ooxml import (
    ensure_ooxml_compliance,
)

logger = logging.getLogger(__name__)


def apply_coloring(
    agent_path: str,
    output_path: str,
    diff_masks: Dict[str, np.ndarray],
    mistake_masks: Dict[str, np.ndarray],
) -> None:
    """
    Apply coloring to Excel workbook based on diff and mistake masks.

    Args:
        agent_path: Path to the agent's output workbook
        output_path: Path to save the colored workbook
        diff_masks: Dict mapping sheet names to diff masks (green borders)
        mistake_masks: Dict mapping sheet names to mistake masks (yellow highlight)
    """
    # Define styles
    green_border = Border(
        left=Side(style="thin", color="00FF00"),
        right=Side(style="thin", color="00FF00"),
        top=Side(style="thin", color="00FF00"),
        bottom=Side(style="thin", color="00FF00"),
    )
    # make it a slightly darker red
    red_fill = PatternFill(start_color="FFB3B3", end_color="FFB3B3", fill_type="solid")

    # First ensure the workbook is OOXML compliant
    compliant_path = ensure_ooxml_compliance(agent_path)

    # Load workbook with openpyxl
    wb = load_workbook(compliant_path)

    for sheet_name in wb.sheetnames:
        if sheet_name not in diff_masks:
            continue

        ws = wb[sheet_name]
        diff_mask = diff_masks[sheet_name]
        mistakes_mask = mistake_masks[sheet_name]

        # Apply coloring based on masks
        rows, cols = diff_mask.shape
        for row in range(rows):
            for col in range(cols):
                # openpyxl uses 1-based indexing
                cell = ws.cell(row=row + 1, column=col + 1)

                # Apply green border for all diff cells
                if diff_mask[row, col]:
                    cell.border = green_border

                # Apply yellow highlight for mistakes (on top of green border)
                if mistakes_mask[row, col]:
                    cell.fill = red_fill

    try:
        wb.save(output_path)
        return
    except Exception as e:
        logger.error(
            f"Error saving workbook to {output_path}: {e}, trying with temp file"
        )

    # Save the colored workbook
    # Save to temporary file first (to avoid issues with network filesystems like Modal Volumes)
    # openpyxl uses zipfile internally which requires full seek support
    # Use /tmp explicitly as it's guaranteed to be writable and support full file operations
    with tempfile.NamedTemporaryFile(
        mode="wb", suffix=".xlsx", delete=False, dir="/tmp"
    ) as temp_file:
        temp_path = temp_file.name

    try:
        # Save workbook to local temp file
        wb.save(temp_path)
        wb.close()
        logger.debug(f"Saved workbook to temp file: {temp_path}")

        # Ensure output directory exists
        output_dir = os.path.dirname(output_path)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir, exist_ok=True)
            logger.debug(f"Created output directory: {output_dir}")

        # Copy from temp to final destination using simple file operations
        with open(temp_path, "rb") as src:
            with open(output_path, "wb") as dst:
                shutil.copyfileobj(src, dst)
        logger.debug(f"Successfully copied colored workbook to {output_path}")
    finally:
        # Clean up temp file
        try:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
                logger.debug(f"Cleaned up temp file: {temp_path}")
        except Exception as e:
            logger.warning(f"Failed to clean up temp file {temp_path}: {e}")
