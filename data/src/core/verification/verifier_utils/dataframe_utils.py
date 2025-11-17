"""
Utility functions for DataFrame operations in Excel verification.
"""

import numpy as np
import pandas as pd

TOLERANCE_REL = 0.01
TOLERANCE_ABS = 1e-3


def load_workbook_as_dataframes(path: str) -> dict[str, pd.DataFrame]:
    """
    Load an Excel workbook using pandas with calamine engine for fast reading.

    Args:
        path: Path to the Excel file

    Returns:
        Dictionary mapping sheet names to DataFrames
    """
    sheets_data = {}
    excel_file = pd.ExcelFile(path, engine="calamine")
    for sheet_name in excel_file.sheet_names:
        df = pd.read_excel(excel_file, sheet_name=sheet_name, header=None)
        sheets_data[sheet_name] = df
    return sheets_data


def align_multiple_dataframes(*dfs: pd.DataFrame, fill_value=None) -> tuple[pd.DataFrame, ...]:
    """
    Align and resize multiple DataFrames to the same shape.

    Args:
        *dfs: Variable number of DataFrames to align (can include None values)
        fill_value: Value to use for missing cells (default: None for numeric, False for boolean)

    Returns:
        Tuple of aligned DataFrames with same shape
    """
    if not dfs:
        return ()

    # Filter out None values to calculate dimensions
    non_none_dfs = [df for df in dfs if df is not None]

    if not non_none_dfs:
        # All dataframes are None - return empty dataframes (0x0)
        return tuple(pd.DataFrame() for _ in dfs)

    max_rows = max(df.shape[0] for df in non_none_dfs)
    max_cols = max(df.shape[1] for df in non_none_dfs)

    # Create aligned dataframes, replacing None with empty dataframes filled with fill_value
    aligned = tuple(
        (
            pd.DataFrame(fill_value, index=range(max_rows), columns=range(max_cols))
            if df is None
            else df.reindex(index=range(max_rows), columns=range(max_cols), fill_value=fill_value)
        )
        for df in dfs
    )

    return aligned


def to_numeric_array(df: pd.DataFrame) -> np.ndarray:
    """
    Convert a DataFrame to a numeric numpy array.
    Non-numeric values become NaN.

    Args:
        df: DataFrame to convert

    Returns:
        Numeric numpy array
    """
    return pd.to_numeric(df.values.flatten(), errors="coerce").reshape(df.shape)


def cells_differ(
    df1: pd.DataFrame,
    df2: pd.DataFrame,
) -> np.ndarray:
    """
    Find numeric cells that differ between two DataFrames from the same sheet.

    Args:
        df1: First DataFrame (input)
        df2: Second DataFrame (golden)

    Returns:
        Boolean mask of cells that differ
    """
    # Align DataFrames to same shape
    df1_aligned, df2_aligned = align_multiple_dataframes(df1, df2)

    # Convert to numeric arrays
    arr1 = to_numeric_array(df1_aligned)
    arr2 = to_numeric_array(df2_aligned)

    # Find cells that are different - just check if they exceed tolerance
    diff_mask = exceeds_tolerance(arr1, arr2)
    return diff_mask


def exceeds_tolerance(arr1: np.ndarray, arr2: np.ndarray) -> np.ndarray:
    """
    Check if differences between arrays exceed tolerance thresholds.
    Handles NaN values - considers NaN != NaN and NaN != any value as exceeding tolerance.
    Uses relative tolerance for normal values and absolute tolerance for near-zero values.

    Args:
        arr1: First numeric array
        arr2: Second numeric array

    Returns:
        Boolean array where True indicates difference exceeds tolerance
    """
    # Check for NaN mismatches (one is NaN, other isn't, or both are NaN)
    nan_mismatch = np.isnan(arr1) != np.isnan(arr2)

    # For numeric comparisons
    abs_diff = np.abs(arr1 - arr2)
    max_abs = np.maximum(np.abs(arr1), np.abs(arr2))

    # Add tiny epsilon to prevent division by zero
    max_abs_safe = np.where(max_abs == 0, np.finfo(float).eps, max_abs)

    # For near-zero values, use absolute tolerance; otherwise use relative tolerance
    relative_diff = np.where(max_abs_safe > TOLERANCE_ABS, abs_diff / max_abs_safe, abs_diff)

    # Return True if either NaN mismatch or numeric difference exceeds tolerance
    # Note: where both are NaN, relative_diff will be NaN, and NaN > TOLERANCE_REL is False
    # But we want matching NaNs to be considered equal, so this works correctly
    result = nan_mismatch | (relative_diff > TOLERANCE_REL)
    return result.astype(bool)  # Ensure boolean dtype
