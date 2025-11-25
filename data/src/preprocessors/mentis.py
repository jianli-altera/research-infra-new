"""Preprocessor for Mentis: Convert init/golden Excel files and supplementary files to attachments."""

import shutil
from pathlib import Path

from data.src.core.utils.naming import sanitize_task_name


def preprocess(input_dir: str, output_dir: str) -> dict:
    """Process Mentis task directories.

    Expected structure:
    - init_<task_name>.xlsx: Starting template
    - golden_<task_name>.xlsx: Solution file
    - prompt.txt: Task instructions
    - supplementary/: Additional reference files

    Output structure:
    - init.xlsx: Main template (from init_<task_name>.xlsx)
    - attached_golden.xlsx: Golden file as attachment

    Note: Tasks with any supplementary files are skipped for now.
    """
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    tasks_created = 0
    errors = []

    for task_source_dir in input_path.iterdir():
        if not task_source_dir.is_dir() or task_source_dir.name.startswith("."):
            continue

        try:
            # Check if supplementary folder exists and has any files - skip if it does
            supplementary_dir = task_source_dir / "supplementary"
            if supplementary_dir.exists() and supplementary_dir.is_dir():
                has_files = any(
                    f.is_file() and not f.name.startswith(".") for f in supplementary_dir.iterdir()
                )
                if has_files:
                    continue  # Skip tasks with supplementary files

            # Sanitize task name for API compatibility
            task_name = sanitize_task_name(task_source_dir.name)
            task_dir = output_path / task_name

            # Find init and golden files
            init_files = list(task_source_dir.glob("init_*.xlsx"))
            golden_files = list(task_source_dir.glob("golden_*.xlsx"))

            if not init_files:
                errors.append(f"{task_name}: No init_*.xlsx file found")
                continue

            if not golden_files:
                errors.append(f"{task_name}: No golden_*.xlsx file found")
                continue

            task_dir.mkdir(parents=True, exist_ok=True)

            # Copy init file as the main template
            init_file = init_files[0]
            shutil.copy2(init_file, task_dir / "init.xlsx")

            # Copy golden file as attachment
            golden_file = golden_files[0]
            shutil.copy2(golden_file, task_dir / "attached_golden.xlsx")

            tasks_created += 1

        except Exception as e:
            errors.append(f"{task_source_dir.name}: {str(e)}")

    return {"success": True, "tasks_created": tasks_created, "errors": errors}
