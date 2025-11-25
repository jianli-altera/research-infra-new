"""Preprocessor modules for converting raw source data into standardized task directories.

Each preprocessor transforms domain-specific input formats into the standard task structure:
- init_*.xlsx: Initial file for the agent
- attached_*.xlsx: Optional solution/reference files
- attached_*.pdf: Optional reference documents

All preprocessors follow the interface: preprocess(input_dir: str, output_dir: str) -> dict
"""

from data.src.preprocessors import (
    acre,
    big_models,
    cpdbox,
    tts_bonus,
    tts_drills,
    tts_tasks,
    wsp_accounting,
)

__all__ = [
    "acre",
    "big_models",
    "cpdbox",
    "tts_bonus",
    "tts_drills",
    "tts_tasks",
    "wsp_accounting",
]
