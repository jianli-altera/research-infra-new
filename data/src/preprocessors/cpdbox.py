"""Preprocessor for cpdbox: CPDbox accounting examples (completed models)."""

import shutil
from pathlib import Path

from data.src.core.utils.naming import sanitize_task_name


def preprocess(input_dir: str, output_dir: str) -> dict:
    """
    Create one task per CPDbox Excel file.
    Each file contains completed examples for reverse-engineering in Stage 1.
    """
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    tasks_created = 0
    errors = []

    excel_files = list(input_path.glob("*.xlsx")) + list(input_path.glob("*.xls"))

    for excel_file in excel_files:
        try:
            task_name = sanitize_task_name(excel_file.stem.replace("&", "and"))
            task_dir = output_path / task_name
            task_dir.mkdir(exist_ok=True)

            shutil.copy2(excel_file, task_dir / f"init_{excel_file.name}")

            tasks_created += 1

        except Exception as e:
            errors.append(f"{excel_file.name}: {str(e)}")

    return {"success": True, "tasks_created": tasks_created, "errors": errors}
