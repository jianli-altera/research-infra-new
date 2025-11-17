"""Task labeling module for assigning domain labels to tasks."""

from .label import extract_labels_from_output, run_label
from .prompts import LABELING_PROMPT

__all__ = [
    "run_label",
    "extract_labels_from_output",
    "LABELING_PROMPT",
]
