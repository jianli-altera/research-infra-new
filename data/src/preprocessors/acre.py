"""Preprocessor for ACRE: Convert non-init Excel files and PDFs to attachments."""

import shutil
from pathlib import Path

from data.src.core.utils.naming import sanitize_task_name


def preprocess(input_dir: str, output_dir: str) -> dict:
    """Process ACRE task directories.

    For each task directory:
    - Copy Excel file containing 'init' (case-insensitive) as the main template
    - Convert all other .xlsx files to attached_{filename}
    - Convert all .pdf files to attached_{filename}
    - Ignore prompt.txt files
    """
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    tasks_created = 0
    errors = []

    for task_source_dir in input_path.iterdir():
        if not task_source_dir.is_dir() or task_source_dir.name.startswith("."):
            continue

        # Skip UNCLEANED directory
        if task_source_dir.name.upper() == "UNCLEANED":
            continue

        try:
            # Sanitize task name for API compatibility
            task_name = sanitize_task_name(task_source_dir.name)
            task_dir = output_path / task_name

            # Find Excel file containing "init" (case-insensitive)
            all_excel = list(task_source_dir.glob("*.xlsx"))
            init_files = [f for f in all_excel if "init" in f.name.lower()]

            if not init_files:
                errors.append(f"{task_name}: No file containing 'init' found")
                continue

            task_dir.mkdir(parents=True, exist_ok=True)

            # Copy init file as the main template
            init_file = init_files[0]
            shutil.copy2(init_file, task_dir / "init.xlsx")

            # Find all other Excel files (excluding the init file) and PDFs
            other_excel_files = [f for f in all_excel if f != init_file]
            pdf_files = list(task_source_dir.glob("*.pdf"))

            # Copy other Excel files as attachments
            for excel_file in other_excel_files:
                shutil.copy2(excel_file, task_dir / f"attached_{excel_file.name}")

            # Copy PDFs as attachments
            for pdf_file in pdf_files:
                shutil.copy2(pdf_file, task_dir / f"attached_{pdf_file.name}")

            tasks_created += 1

        except Exception as e:
            errors.append(f"{task_source_dir.name}: {str(e)}")

    return {"success": True, "tasks_created": tasks_created, "errors": errors}
