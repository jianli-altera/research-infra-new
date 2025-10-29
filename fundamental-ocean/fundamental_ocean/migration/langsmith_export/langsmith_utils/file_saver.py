#!/usr/bin/env python3
"""
File saving utilities for LangSmith trace data.

Saves conversation threads to local JSON files for inspection and debugging.
"""

import json
import os
from datetime import datetime
from typing import Dict, List


def save_threads_to_files(threads: Dict[str, List[Dict]], project: str) -> str:
    """
    Save conversation threads to individual JSON files.

    Creates a timestamped directory and saves each thread as a separate JSON file.

    Args:
        threads: Dictionary mapping trace_id to list of run dictionaries
        project: Project name (used in directory name)

    Returns:
        Path to the created directory
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = f"data/threads_{project}_{timestamp}"

    os.makedirs(output_dir, exist_ok=True)
    print(f"\n📁 Saving to: {output_dir}")

    for trace_id, runs in threads.items():
        # Sanitize trace_id for use as filename
        safe_trace_id = _sanitize_filename(trace_id)
        trace_file = os.path.join(output_dir, f"{safe_trace_id}.json")

        # Save thread data
        with open(trace_file, "w") as f:
            json.dump(
                {
                    "trace_id": trace_id,
                    "turns": len(runs),
                    "runs": runs,
                },
                f,
                indent=2,
                default=str,
            )

    print(f"✅ Saved {len(threads)} traces to {output_dir}/")
    return output_dir


def _sanitize_filename(filename: str) -> str:
    """Remove characters that are problematic in filenames."""
    replacements = {
        "/": "_",
        "\\": "_",
        ":": "_",
        "*": "_",
        "?": "_",
        '"': "_",
        "<": "_",
        ">": "_",
        "|": "_",
    }

    for char, replacement in replacements.items():
        filename = filename.replace(char, replacement)

    return filename
