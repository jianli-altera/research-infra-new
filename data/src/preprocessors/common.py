"""Common preprocessing utilities shared across preprocessors."""

import shutil
from pathlib import Path

from data.src.core.utils.excel import find_and_copy_template
from data.src.core.utils.naming import sanitize_task_name


def preprocess_flattened_tts_directories(input_dir: str, output_dir: str) -> dict:
    """Process flattened TTS directories (tasks or drills).

    Args:
        input_dir: Path to directory containing task subdirectories
        output_dir: Path to output directory for processed tasks

    Returns:
        Dict with keys: success (bool), tasks_created (int), errors (list[str])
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
            # Sanitize task name for API compatibility
            task_name = sanitize_task_name(task_source_dir.name)
            task_dir = output_path / task_name

            # Find and copy template file
            success, error = find_and_copy_template(task_source_dir, task_dir)
            if not success:
                errors.append(f"{task_name}: {error}")
                continue

            # Copy solution and PDF files
            solution_files = list(task_source_dir.glob("*solution*.xlsx"))
            pdf_files = list(task_source_dir.glob("*.pdf"))

            if solution_files:
                shutil.copy2(solution_files[0], task_dir / "attached_solution.xlsx")

            for pdf_file in pdf_files:
                shutil.copy2(pdf_file, task_dir / f"attached_{pdf_file.name}")

            tasks_created += 1

        except Exception as e:
            errors.append(f"{task_source_dir.name}: {str(e)}")

    return {"success": True, "tasks_created": tasks_created, "errors": errors}
