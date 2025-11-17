"""SpreadsheetBench evaluation and analysis module.

This module provides tools for evaluating agent performance against the SpreadsheetBench dataset,
including multi-run analysis, aggregation, and verification.
"""

from data.src.spreadsheetbench.verification import load_ssb_dataset, verify_screening_outputs
from data.src.spreadsheetbench.verifier_spreadsheetbench import verify_binary

__all__ = [
    "load_ssb_dataset",
    "verify_screening_outputs",
    "verify_binary",
]
