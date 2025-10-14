"""Common types and models for cell comparison utilities."""

from typing import Callable, Optional

from benchmarking.programmatic_verification.workbook_proxy import Cell
from pydantic import BaseModel, Field

# Type alias for comparator functions
ComparatorFunction = Callable[[Cell, Cell], Optional[float]]


class ImperfectCell(BaseModel):
    """Details about a cell mismatch during comparison."""

    # For range comparisons (grid-based)
    row: Optional[int] = None
    column: Optional[int] = None

    # Cell address (e.g., "Sheet1!A1") when available
    cell_address: Optional[str] = None

    # Score from the comparator function
    score: float


class CompareResult(BaseModel):
    """Result of a cell comparison operation."""

    imperfect_cells: list[ImperfectCell] = Field(default_factory=list)
    total_cells: int = 0
    total_score: float = 0.0
    normalized_score: float = 0.0

    def add_imperfect_cell(
        self,
        score: float,
        row: Optional[int] = None,
        column: Optional[int] = None,
        cell_address: Optional[str] = None,
    ):
        """Add a mismatch to the result with typed fields."""
        imperfect = ImperfectCell(
            row=row, column=column, cell_address=cell_address, score=score
        )
        self.imperfect_cells.append(imperfect)
