"""Preprocessor for wsp_accounting: Extract Exercise/Answer sheet pairs."""

from pathlib import Path

import openpyxl

from data.src.core.utils.excel import copy_cells_with_styles
from data.src.core.utils.naming import sanitize_task_name


def preprocess(input_dir: str, output_dir: str) -> dict:
    """
    Extract Exercise/Answer sheet pairs from WSP_advanced_accounting.xlsx.
    Each pair becomes a task with init (exercise) and attached (answer).
    """
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    tasks_created = 0
    errors = []

    wsp_file = input_path / "WSP_advanced_accounting.xlsx"
    if not wsp_file.exists():
        return {
            "success": False,
            "tasks_created": 0,
            "errors": ["WSP_advanced_accounting.xlsx not found"],
        }

    try:
        wb = openpyxl.load_workbook(wsp_file)

        exercise_sheets = [s for s in wb.sheetnames if "exercise" in s.lower()]
        answer_sheets = [s for s in wb.sheetnames if "answer" in s.lower()]

        for exercise_name in exercise_sheets:
            try:
                answer_name = None
                base_name = exercise_name.lower().replace("exercise", "").strip()

                for answer in answer_sheets:
                    if base_name in answer.lower().replace("answer", "").strip():
                        answer_name = answer
                        break

                if not answer_name:
                    errors.append(f"{exercise_name}: No matching answer sheet")
                    continue

                task_name = sanitize_task_name(base_name.replace("&", "and"))
                if not task_name:
                    task_name = f"task_{tasks_created + 1}"
                task_dir = output_path / task_name
                task_dir.mkdir(exist_ok=True)

                init_wb = openpyxl.Workbook()
                init_wb.remove(init_wb.active)
                src_sheet = wb[exercise_name]
                dest_sheet = init_wb.create_sheet(src_sheet.title)
                copy_cells_with_styles(src_sheet, dest_sheet)

                init_file = task_dir / f"init_{exercise_name}.xlsx"
                init_wb.save(init_file)

                answer_wb = openpyxl.Workbook()
                answer_wb.remove(answer_wb.active)
                src_sheet = wb[answer_name]
                dest_sheet = answer_wb.create_sheet(src_sheet.title)
                copy_cells_with_styles(src_sheet, dest_sheet)

                answer_file = task_dir / "attached_solution.xlsx"
                answer_wb.save(answer_file)

                tasks_created += 1

            except Exception as e:
                errors.append(f"{exercise_name}: {str(e)}")

    except Exception as e:
        return {
            "success": False,
            "tasks_created": 0,
            "errors": [f"Failed to load workbook: {str(e)}"],
        }

    return {"success": True, "tasks_created": tasks_created, "errors": errors}
