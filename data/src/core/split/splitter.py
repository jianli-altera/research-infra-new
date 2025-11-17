"""Split Excel files into init.xlsx and golden.xlsx based on sheet naming."""

import shutil
from pathlib import Path

import openpyxl

from data.src.core.utils.excel import (
    copy_sheet,
    get_sheet_names,
    read_excel,
    write_excel,
)
from data.src.core.utils.exceptions import ValidationError


def split_task(task_xlsx_path: str, output_dir: str) -> dict:
    """
    Split Excel file into init and golden files based on sheet naming.

    Args:
        task_xlsx_path: Path to Excel file (e.g., init_*.xlsx, task.xlsx)
        output_dir: Output directory for split files

    Returns:
        {
            "success": True,
            "init_file": "init.xlsx",
            "golden_file": "golden.xlsx",
            "golden_data_only_file": "golden_data_only.xlsx",
            "query_file": "query.txt",
            "sheets_processed": {
                "init_sheets": ["Income_Statement_init"],
                "golden_sheets": ["Income_Statement_golden"],
                "shared_sheets": ["Reference_Data"]
            }
        }

    Raises:
        FileNotFoundError: Excel file not found
        ValidationError: Invalid sheet structure
    """
    task_path = Path(task_xlsx_path)
    if not task_path.exists():
        raise FileNotFoundError(f"Excel file not found: {task_xlsx_path}")

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # Read Excel file
    try:
        workbook = read_excel(task_xlsx_path)
    except Exception as e:
        raise ValidationError(f"Failed to read Excel file: {e}") from e

    sheet_names = get_sheet_names(workbook)

    # Categorize sheets
    init_sheets = []
    golden_sheets = []
    shared_sheets = []

    for sheet_name in sheet_names:
        if sheet_name.endswith("_init"):
            init_sheets.append(sheet_name)
        elif sheet_name.endswith("_golden"):
            golden_sheets.append(sheet_name)
        else:
            shared_sheets.append(sheet_name)

    # Create init.xlsx
    init_workbook = openpyxl.Workbook()
    # Remove default sheet
    if "Sheet" in init_workbook.sheetnames:
        init_workbook.remove(init_workbook["Sheet"])

    # Copy init sheets (remove _init suffix)
    for sheet_name in init_sheets:
        source_sheet = workbook[sheet_name]
        target_name = sheet_name.replace("_init", "")
        copy_sheet(source_sheet, init_workbook, target_name)

    # Copy shared sheets to init
    for sheet_name in shared_sheets:
        source_sheet = workbook[sheet_name]
        copy_sheet(source_sheet, init_workbook, sheet_name)

    # Create golden.xlsx
    golden_workbook = openpyxl.Workbook()
    # Remove default sheet
    if "Sheet" in golden_workbook.sheetnames:
        golden_workbook.remove(golden_workbook["Sheet"])

    # Copy golden sheets (remove _golden suffix)
    for sheet_name in golden_sheets:
        source_sheet = workbook[sheet_name]
        target_name = sheet_name.replace("_golden", "")
        copy_sheet(source_sheet, golden_workbook, target_name)

    # Copy shared sheets to golden
    for sheet_name in shared_sheets:
        source_sheet = workbook[sheet_name]
        copy_sheet(source_sheet, golden_workbook, sheet_name)

    # Save files
    init_file_path = output_path / "init.xlsx"
    golden_file_path = output_path / "golden.xlsx"
    golden_data_only_path = output_path / "golden_data_only.xlsx"

    write_excel(init_workbook, str(init_file_path))
    write_excel(golden_workbook, str(golden_file_path))

    # Create golden_data_only.xlsx with computed values instead of formulas
    # Load the original file with data_only=True to get computed values
    workbook_data = openpyxl.load_workbook(task_xlsx_path, data_only=True)

    # Create golden_data_only workbook
    golden_data_only = openpyxl.Workbook()
    if "Sheet" in golden_data_only.sheetnames:
        golden_data_only.remove(golden_data_only["Sheet"])

    # Copy golden sheets with computed values only
    for sheet_name in golden_sheets:
        source_sheet = workbook_data[sheet_name]
        target_name = sheet_name.replace("_golden", "")
        copy_sheet(source_sheet, golden_data_only, target_name)

    # Copy shared sheets with computed values
    for sheet_name in shared_sheets:
        source_sheet = workbook_data[sheet_name]
        copy_sheet(source_sheet, golden_data_only, sheet_name)

    write_excel(golden_data_only, str(golden_data_only_path))

    # Copy query.txt if exists
    query_source = task_path.parent / "query.txt"
    query_target = output_path / "query.txt"
    query_copied = False

    if query_source.exists():
        shutil.copy(query_source, query_target)
        query_copied = True

    return {
        "success": True,
        "init_file": "init.xlsx",
        "golden_file": "golden.xlsx",
        "golden_data_only_file": "golden_data_only.xlsx",
        "query_file": "query.txt" if query_copied else None,
        "sheets_processed": {
            "init_sheets": init_sheets,
            "golden_sheets": golden_sheets,
            "shared_sheets": shared_sheets,
        },
    }
