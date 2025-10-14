"""Compare individual Excel cells with composable utils."""

from typing import Any

from fuzzywuzzy import fuzz
from benchmarking.programmatic_verification.workbook_proxy import Cell


def has_formula(cell: Cell) -> bool:
    """
    Check if a cell contains a formula.

    Args:
        cell: Cell to check

    Returns:
        True if cell contains a formula, False otherwise
    """
    # Check if cell has a formula attribute and it's not None/empty
    return cell.formula is not None and cell.formula != ""


def is_string(value: Any) -> bool:
    """
    Check if a value is a string.
    """
    return isinstance(value, str)


def formula_presence_score(cell1: Cell, cell2: Cell) -> float:
    """
    Calculate score based on formula presence matching between two cells.

    Args:
        cell1: First cell
        cell2: Second cell

    Returns:
        Score: 1.0 if both cells have formulas or both don't, 0.0 otherwise
    """
    has_formula1 = has_formula(cell1)
    has_formula2 = has_formula(cell2)

    if has_formula1 == has_formula2:
        return 1.0
    return 0.0


def is_numeric(value: Any) -> bool:
    """
    Check if a value is numeric.
    """
    return isinstance(value, (int, float))


def string_matching_score(cell1: Cell, cell2: Cell) -> float:
    """
    Calculate fuzzy string matching score between two values.

    Args:
        value1: First value
        value2: Second value
        threshold: Minimum similarity percentage for a match (default: 80)

    Returns:
        Score between 0.0 and 1.0 based on string similarity
    """
    value1 = cell1.value
    value2 = cell2.value
    # Convert both to strings
    str1 = str(value1) if value1 is not None else ""
    str2 = str(value2) if value2 is not None else ""

    similarity_ratio = fuzz.ratio(str1, str2)

    # Return normalized score (0-100 to 0-1)
    return similarity_ratio / 100.0


def equivalence_score(cell1: Cell, cell2: Cell) -> float:
    """
    Calculate score based on rough equivalence of cell values.

    Uses is_numeric and string_matching_score to determine equivalence.

    Args:
        cell1: First cell
        cell2: Second cell

    Returns:
        Score: 1.0 if values are roughly equivalent, 0.0 otherwise
    """
    if is_numeric(cell1.value):
        return numeric_score(cell1, cell2)

    return string_matching_score(cell1, cell2)


def numeric_score(cell1: Cell, cell2: Cell, tolerance: float = 0.0001) -> float:
    """
    Calculate score based on numeric value similarity within tolerance.

    Args:
        cell1: First cell
        cell2: Second cell
        tolerance: Allowed difference between values (default: 0.0001)

    Returns:
        Score: 1.0 if values match within tolerance, 0.0 otherwise
    """
    val1 = cell1.value
    val2 = cell2.value

    # if one value is numeric and the other is not, return 0
    if is_numeric(val1) != is_numeric(val2):
        return 0.0

    # Handle None values
    if val1 is None and val2 is None:
        return 1.0
    if val1 is None or val2 is None:
        return 0.0

    if abs(val1 - val2) <= tolerance:
        return 1.0
    else:
        return 0.0


def exact_value_score(cell1: Cell, cell2: Cell) -> float:
    """
    Calculate score based on direct value equality.

    Args:
        cell1: First cell
        cell2: Second cell

    Returns:
        Score: 1.0 if values match, 0.0 otherwise
    """
    if cell1.value == cell2.value:
        return 1.0
    else:
        return 0.0


def equality_score(cell1: Cell, cell2: Cell) -> float:
    """
    Calculate score based on direct value equality (alias for value_score).

    Args:
        cell1: First cell
        cell2: Second cell

    Returns:
        Score: 1.0 if values match, 0.0 otherwise
    """
    return exact_value_score(cell1, cell2)


def exact_formula_score(cell1: Cell, cell2: Cell) -> float:
    """
    Calculate score based on exact formula text matching.

    Args:
        cell1: First cell
        cell2: Second cell

    Returns:
        Score: 1.0 if formula text matches (or both have no formulas), 0.0 otherwise
    """
    # Check if both have formulas
    has_formula1 = has_formula(cell1)
    has_formula2 = has_formula(cell2)

    if has_formula1 != has_formula2:
        return 0.0

    # If neither has a formula, they match on formula criteria
    if not has_formula1:
        return 1.0

    # Both have formulas, check if they match
    # The new Cell type has a direct formula attribute
    if cell1.formula == cell2.formula:
        return 1.0
    else:
        return 0.0
