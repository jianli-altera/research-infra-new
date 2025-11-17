"""Excel file utilities."""

import shutil
from pathlib import Path

import openpyxl
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet

# Monkey patch openpyxl to handle newer Excel files with isReadOnly attribute
# This is a known compatibility issue with Excel files created by newer versions
_original_defined_name_init = DefinedName.__init__


def _patched_defined_name_init(self, *args, **kwargs):
    """Wrapper that filters out unsupported parameters like isReadOnly."""
    kwargs.pop("isReadOnly", None)
    _original_defined_name_init(self, *args, **kwargs)


DefinedName.__init__ = _patched_defined_name_init


def read_excel(file_path: str) -> Workbook:
    """
    Read Excel file.

    Args:
        file_path: Path to .xlsx file

    Returns:
        Workbook object

    Raises:
        FileNotFoundError: File doesn't exist
        InvalidFileException: Not a valid Excel file
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    try:
        workbook = openpyxl.load_workbook(file_path, data_only=False)
        return workbook
    except Exception as e:
        raise openpyxl.utils.exceptions.InvalidFileException(
            f"Invalid Excel file: {file_path}"
        ) from e


def write_excel(workbook: Workbook, output_path: str):
    """
    Write Excel file.

    Args:
        workbook: Workbook object
        output_path: Output path
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output_path)


def get_sheet_names(workbook: Workbook) -> list[str]:
    """
    Get list of sheet names.

    Args:
        workbook: Workbook object

    Returns:
        List of sheet names
    """
    return workbook.sheetnames


def copy_sheet(source_sheet: Worksheet, target_workbook: Workbook, target_name: str) -> Worksheet:
    """
    Copy sheet to another workbook.

    Args:
        source_sheet: Sheet to copy
        target_workbook: Target workbook
        target_name: Name for new sheet

    Returns:
        New sheet in target workbook
    """
    # Create new sheet in target workbook
    target_sheet = target_workbook.create_sheet(title=target_name)

    # Copy cell values, formulas, and formats
    for row in source_sheet.iter_rows():
        for cell in row:
            target_cell = target_sheet[cell.coordinate]

            # Copy value or formula
            if cell.value is not None:
                target_cell.value = cell.value

            # Copy formatting
            if cell.has_style:
                target_cell.font = cell.font.copy()
                target_cell.border = cell.border.copy()
                target_cell.fill = cell.fill.copy()
                target_cell.number_format = cell.number_format
                target_cell.protection = cell.protection.copy()
                target_cell.alignment = cell.alignment.copy()

    # Copy column widths
    for col_letter, col_dim in source_sheet.column_dimensions.items():
        target_sheet.column_dimensions[col_letter].width = col_dim.width

    # Copy row heights
    for row_num, row_dim in source_sheet.row_dimensions.items():
        target_sheet.row_dimensions[row_num].height = row_dim.height

    # Copy merged cells
    for merged_range in source_sheet.merged_cells.ranges:
        target_sheet.merge_cells(str(merged_range))

    return target_sheet


def find_and_copy_template(
    source_dir: Path, target_dir: Path, prefix: str = "init_"
) -> tuple[bool, str | None]:
    """Find template file and copy to target directory with prefix.

    Args:
        source_dir: Directory containing template file
        target_dir: Directory to copy template to
        prefix: Prefix for copied file name (default: "init_")

    Returns:
        Tuple of (success: bool, error_message: str | None)

    Example:
        success, error = find_and_copy_template(
            Path("data/sources/task1"),
            Path("data/processed/task1"),
            prefix="init_"
        )
    """
    template_files = list(source_dir.glob("*template*.xlsx"))

    if not template_files:
        return False, "No template file found"

    target_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(template_files[0], target_dir / f"{prefix}{template_files[0].name}")

    return True, None


def copy_cells_with_styles(source_sheet: Worksheet, dest_sheet: Worksheet):
    """Copy all cells from source sheet to destination sheet with full styling.

    Args:
        source_sheet: Source worksheet to copy from
        dest_sheet: Destination worksheet to copy to

    Note:
        This is a simplified version for preprocessors that need to copy
        cells within the same workbook. For cross-workbook copying, use
        copy_sheet() instead.
    """
    for row in source_sheet.iter_rows():
        for cell in row:
            dest_cell = dest_sheet[cell.coordinate]
            dest_cell.value = cell.value
            if cell.has_style:
                dest_cell.font = cell.font.copy()
                dest_cell.border = cell.border.copy()
                dest_cell.fill = cell.fill.copy()
                dest_cell.number_format = cell.number_format
                dest_cell.protection = cell.protection.copy()
                dest_cell.alignment = cell.alignment.copy()
