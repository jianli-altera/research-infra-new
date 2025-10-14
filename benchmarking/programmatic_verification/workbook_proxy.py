import logging
import os
from typing import Any, NamedTuple, Optional

import openpyxl
import pandas as pd
from openpyxl import Workbook
from benchmarking.programmatic_verification.spreadjs_to_ooxml import (
    ensure_ooxml_compliance,
)

logger = logging.getLogger(__name__)


class Cell(NamedTuple):
    """
    Extended cell type that includes both value and formula information.
    """

    value: Any  # The calculated value from the cell
    formula: Optional[str]  # The formula string if the cell contains a formula
    row: int  # Row index (1-based)
    column: int  # Column index (1-based)
    coordinate: str  # Cell coordinate (e.g., 'A1')
    sheet_name: str  # Sheet name


class WorkbookProxy:
    """
    Proxy class that maintains two versions of a workbook:
    - formula_wb: Contains formulas but not calculated values
    - value_wb: Contains calculated values but not formulas
    openpyxl only supports data_only=True or data_only=False, not both.

    """

    def __init__(self, file_path: str):
        """
        Initialize WorkbookProxy from a file path.

        Args:
            file_path: Path to the Excel file

        Raises:
            FileNotFoundError: If file doesn't exist
            Exception: If file reading or conversion fails
        """
        logger.debug(f"Initializing WorkbookProxy from: {file_path}")

        # Verify file exists
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        # Convert to OOXML standard
        compliant_path = ensure_ooxml_compliance(file_path)

        # Load both versions of the workbook
        # formula_wb has formulas but no calculated values
        self.formula_wb: Workbook = openpyxl.load_workbook(
            compliant_path, read_only=True, data_only=False
        )

        # value_wb has calculated values but no formulas
        self.value_wb: Workbook = openpyxl.load_workbook(
            compliant_path, read_only=True, data_only=True
        )

        logger.debug("WorkbookProxy initialized successfully")

    def get_values_dataframe(self, sheet_name: str) -> Optional[pd.DataFrame]:
        """
        Get a DataFrame with calculated values for a given sheet name.

        Args:
            sheet_name: Name of the sheet

        Returns:
            DataFrame with cell values (calculated), or None if sheet doesn't exist
        """
        if sheet_name not in self.value_wb.sheetnames:
            return None

        worksheet = self.value_wb[sheet_name]

        # Get calculated values
        data = []
        for row in worksheet.iter_rows(values_only=True):
            data.append(list(row))

        if not data:
            return pd.DataFrame()

        return pd.DataFrame(data)

    def get_formulas_dataframe(self, sheet_name: str) -> Optional[pd.DataFrame]:
        """
        Get a DataFrame with formulas for a given sheet name.

        Args:
            sheet_name: Name of the sheet

        Returns:
            DataFrame with formulas (not calculated), or None if sheet doesn't exist
        """
        if sheet_name not in self.formula_wb.sheetnames:
            return None

        worksheet = self.formula_wb[sheet_name]

        # Get formulas - only include cells that start with '=' or are array formulas
        data = []
        for row in worksheet.iter_rows():
            row_data = []
            for cell in row:
                value = cell.value
                # Check if it's an array formula object
                if hasattr(value, "__class__") and value.__class__.__name__ in [
                    "ArrayFormula",
                    "CellFormula",
                ]:
                    # For formula objects, use .text attribute
                    row_data.append(getattr(value, "text", None))
                elif isinstance(value, str) and value.startswith("="):
                    # Regular formula string
                    row_data.append(value)
                else:
                    # Not a formula
                    row_data.append(None)
            data.append(row_data)

        if not data:
            return pd.DataFrame()

        return pd.DataFrame(data)

    def close(self) -> None:
        """
        Clean up resources by closing both workbooks.
        """
        if self.formula_wb:
            try:
                self.formula_wb.close()
            except Exception as e:
                logger.debug(f"Could not close formula workbook: {e}")

        if self.value_wb:
            try:
                self.value_wb.close()
            except Exception as e:
                logger.debug(f"Could not close value workbook: {e}")
