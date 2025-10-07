"""Test utilities for programmatic verification."""

from .compare_cell_list import (
    compare_cell_list,
    compare_workbook_cell_addresses,
)
from .compare_cell_utils import (
    equality_score,
    equivalence_score,
    exact_formula_score,
    formula_presence_score,
    has_formula,
    numeric_score,
    string_matching_score,
)
from .compare_range import (
    compare_ranges,
    compare_workbook_ranges,
)
from .compare_types import (
    ComparatorFunction,
    CompareResult,
    ImperfectCell,
)
from .dedoop_cells import (
    dedupe_cells_by_coordinate,
)
from .excel_address_utils import (
    CellAddress,
    CellRange,
    column_letter_to_number,
    column_number_to_letter,
    coordinates_to_excel_address,
    parse_excel_address,
    parse_excel_range,
)
from .get_cells_by_address_fast import (
    get_cells_by_address_fast,
)
from .get_range_tuple import get_range_tuple

__all__ = [
    "CellAddress",
    "CellRange",
    "parse_excel_address",
    "parse_excel_range",
    "column_letter_to_number",
    "column_number_to_letter",
    "coordinates_to_excel_address",
    "has_formula",
    "exact_formula_score",
    "numeric_score",
    "equality_score",
    "formula_presence_score",
    "equivalence_score",
    "string_matching_score",
    "ComparatorFunction",
    "CompareResult",
    "ImperfectCell",
    "compare_ranges",
    "compare_workbook_ranges",
    "compare_cell_list",
    "compare_workbook_cell_addresses",
    "get_range_tuple",
    "dedupe_cells_by_coordinate",
    "get_cells_by_address_fast",
]
