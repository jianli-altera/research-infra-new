#!/usr/bin/env python3
"""Extraction utilities for task labeling outputs."""

import json
import logging
from pathlib import Path

from openpyxl import load_workbook

from data.src.core.verification.verifier_utils.spreadjs_to_ooxml import (
    ensure_ooxml_compliance,
)

logger = logging.getLogger(__name__)


def extract_labeling_from_analysis(analysis_xlsx_path: Path, task_name: str) -> dict | None:
    """Extract labels, difficulty, and prompt from _analysis sheet.

    Expected cell positions:
    - A1: Labels (comma-separated list)
    - A2: Difficulty (number 1-10)
    - A3: Prompt (1-2 sentence task description)

    Args:
        analysis_xlsx_path: Path to the analysis output xlsx file
        task_name: Task name for logging

    Returns:
        Dict with keys: labels (list[str]), difficulty (int), prompt (str)
        Or None if error or _analysis sheet not found
    """
    try:
        # Ensure OOXML compliance first to avoid isReadOnly errors
        compliant_path = ensure_ooxml_compliance(str(analysis_xlsx_path))
        wb = load_workbook(compliant_path, data_only=True)

        if "_analysis" not in wb.sheetnames:
            logger.warning(f"[{task_name}] _analysis sheet not found in workbook")
            wb.close()
            return None

        sheet = wb["_analysis"]

        # Extract A1: Labels (comma-separated)
        labels_raw = sheet["A1"].value
        if labels_raw:
            # Split by comma and strip whitespace
            labels = [label.strip() for label in str(labels_raw).split(",") if label.strip()]
        else:
            logger.warning(f"[{task_name}] Labels (A1) is empty")
            labels = []

        # Extract A2: Difficulty (number 1-10)
        difficulty_raw = sheet["A2"].value
        try:
            difficulty = int(difficulty_raw) if difficulty_raw else None
            if difficulty and not (1 <= difficulty <= 10):
                logger.warning(f"[{task_name}] Difficulty {difficulty} out of range (1-10)")
                difficulty = None
        except (ValueError, TypeError):
            logger.warning(f"[{task_name}] Invalid difficulty value: {difficulty_raw}")
            difficulty = None

        # Extract A3: Prompt
        prompt_raw = sheet["A3"].value
        prompt = str(prompt_raw).strip() if prompt_raw else None
        if not prompt:
            logger.warning(f"[{task_name}] Prompt (A3) is empty")

        wb.close()

        result = {
            "labels": labels,
            "difficulty": difficulty,
            "prompt": prompt,
        }

        logger.debug(f"[{task_name}] Extracted: {len(labels)} labels, difficulty={difficulty}")
        return result

    except Exception as e:
        logger.error(f"[{task_name}] Failed to extract labeling data: {e}")
        return None


def extract_and_save_labeling_per_task(output_dir: Path) -> dict:
    """Extract labeling data from each task output and save as JSON per folder.

    For each task folder in output_dir:
    - Look for output.xlsx (agent output)
    - Extract labels, difficulty, prompt from _analysis sheet
    - Save as metadata.json in the task folder

    Args:
        output_dir: Directory containing task output folders

    Returns:
        Dict mapping task_id to extracted metadata
    """
    metadata_by_task = {}

    if not output_dir.exists():
        logger.error(f"Output directory not found: {output_dir}")
        return metadata_by_task

    for task_dir in output_dir.iterdir():
        if not task_dir.is_dir():
            continue

        task_id = task_dir.name

        # Look for any .xlsx file (excluding OOXML compliance files)
        xlsx_files = [f for f in task_dir.glob("*.xlsx") if "_ooxml_compliant" not in f.name]
        if not xlsx_files:
            logger.warning(f"[{task_id}] No .xlsx file found")
            continue

        output_file = xlsx_files[0]  # Use first xlsx file found
        if len(xlsx_files) > 1:
            logger.debug(f"[{task_id}] Multiple .xlsx files found, using {output_file.name}")

        # Extract metadata
        metadata = extract_labeling_from_analysis(output_file, task_id)

        if metadata:
            metadata_by_task[task_id] = metadata

            # Save as metadata.json in task folder
            metadata_path = task_dir / "metadata.json"
            with open(metadata_path, "w") as f:
                json.dump(metadata, f, indent=2)

            logger.info(
                f"[{task_id}] Saved metadata: {len(metadata['labels'])} labels, "
                f"difficulty={metadata['difficulty']}"
            )
        else:
            logger.warning(f"[{task_id}] Failed to extract metadata")

    logger.info(
        f"Extracted metadata for {len(metadata_by_task)}/{len(list(output_dir.iterdir()))} tasks"
    )
    return metadata_by_task
