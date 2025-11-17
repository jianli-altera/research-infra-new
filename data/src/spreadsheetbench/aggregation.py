#!/usr/bin/env python3
"""Aggregation logic for combining multiple agent runs with init and golden files."""

import logging
from collections import defaultdict
from copy import copy
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import Cell
from openpyxl.worksheet.worksheet import Worksheet

logger = logging.getLogger(__name__)


def aggregate_runs(
    screening_dir: Path, golden_source_dir: Path, output_dir: Path
) -> tuple[list[str], list[str]]:
    """Aggregate multiple agent runs with golden into comparison workbooks.

    Returns:
        (success_list, error_list)
    """
    logger.info(f"Aggregating runs from {screening_dir}")

    # Group directories by base task name (strip _run_X suffix)
    task_dirs = [d for d in screening_dir.iterdir() if d.is_dir()]
    grouped_tasks = defaultdict(list)

    for task_dir in task_dirs:
        dir_name = task_dir.name
        if "_run_" in dir_name:
            base_name = dir_name.rsplit("_run_", 1)[0]
        else:
            base_name = dir_name
        grouped_tasks[base_name].append(task_dir)

    logger.info(f"Found {len(grouped_tasks)} unique tasks with {len(task_dirs)} total runs")

    success = []
    errors = []

    for base_task_name, run_dirs in grouped_tasks.items():
        try:
            # Find golden file
            golden_task_dir = golden_source_dir / base_task_name
            if not golden_task_dir.exists():
                logger.warning(f"No golden dir for {base_task_name}")
                errors.append(base_task_name)
                continue

            golden_files = list(golden_task_dir.glob("*golden*.xlsx"))
            if not golden_files:
                logger.warning(f"No golden file for {base_task_name}")
                errors.append(base_task_name)
                continue

            golden_file = golden_files[0]

            # Collect agent run files (prefer colored outputs)
            agent_run_files = []
            for run_dir in sorted(run_dirs, key=lambda d: d.name):
                colored_files = list(run_dir.glob("*colored*.xlsx"))
                if colored_files:
                    agent_run_files.append(colored_files[0])
                else:
                    init_files = list(run_dir.glob("*init*.xlsx"))
                    if init_files:
                        agent_run_files.append(init_files[0])

            if not agent_run_files:
                logger.warning(f"No agent run files for {base_task_name}")
                errors.append(base_task_name)
                continue

            # Create output workbook
            task_output_dir = output_dir / base_task_name
            task_output_dir.mkdir(parents=True, exist_ok=True)

            # Find init file for initial state
            init_file = None
            init_files = list(golden_task_dir.glob("*init*.xlsx"))
            if init_files:
                init_file = init_files[0]

            # Start with init workbook as base (already has all initial sheets)
            if init_file:
                aggregated_wb = load_workbook(init_file, data_only=False)
            else:
                # Fallback: create empty workbook
                logger.warning(f"No init file found for {base_task_name}")
                aggregated_wb = Workbook()
                aggregated_wb.remove(aggregated_wb.active)

            # Load workbooks
            golden_wb = load_workbook(golden_file, data_only=False)
            agent_wbs = [load_workbook(f, data_only=False) for f in agent_run_files]

            # Identify changed sheets (sheets that differ from init)
            changed_sheets = set()
            for sheet_name in golden_wb.sheetnames:
                golden_sheet = golden_wb[sheet_name]

                # Check if sheet changed from init
                if sheet_name in aggregated_wb.sheetnames:
                    if not sheets_are_identical(golden_sheet, aggregated_wb[sheet_name]):
                        changed_sheets.add(sheet_name)
                else:
                    # Sheet exists in golden but not in init - treat as changed
                    changed_sheets.add(sheet_name)
                    # Add init version if it doesn't exist
                    copy_sheet_to_workbook(golden_sheet, aggregated_wb, sheet_name)

            # Add golden versions for changed sheets
            for sheet_name in changed_sheets:
                copy_sheet_to_workbook(golden_wb[sheet_name], aggregated_wb, f"golden_{sheet_name}")

            # Add agent run versions for changed sheets
            for run_idx, agent_wb in enumerate(agent_wbs, 1):
                for sheet_name in changed_sheets:
                    if sheet_name in agent_wb.sheetnames:
                        copy_sheet_to_workbook(
                            agent_wb[sheet_name],
                            aggregated_wb,
                            f"agent_run{run_idx}_{sheet_name}",
                        )

            # Close and save
            golden_wb.close()
            for wb in agent_wbs:
                wb.close()

            output_file = task_output_dir / f"init_{base_task_name}.xlsx"
            aggregated_wb.save(output_file)
            aggregated_wb.close()

            logger.info(f"[{base_task_name}] Aggregated {len(agent_run_files)} runs")
            success.append(base_task_name)

        except Exception as e:
            logger.error(f"Failed to aggregate {base_task_name}: {e}")
            errors.append(base_task_name)

    logger.info(f"Aggregation complete: {len(success)}/{len(grouped_tasks)} succeeded")
    return success, errors


def sheets_are_identical(sheet1: Worksheet, sheet2: Worksheet) -> bool:
    """Check if two sheets have identical content."""
    if sheet1.max_row != sheet2.max_row or sheet1.max_column != sheet2.max_column:
        return False

    for row in range(1, sheet1.max_row + 1):
        for col in range(1, sheet1.max_column + 1):
            if sheet1.cell(row, col).value != sheet2.cell(row, col).value:
                return False
    return True


def copy_sheet_to_workbook(source_sheet: Worksheet, target_wb: Workbook, target_name: str) -> None:
    """Copy sheet with styling to target workbook (optimized)."""
    target_sheet = target_wb.create_sheet(target_name)

    # Batch copy all cells with values and styles
    for row in source_sheet.iter_rows():
        for cell in row:
            if cell.value is None and not cell.has_style:
                continue

            target_cell: Cell = target_sheet[cell.coordinate]
            target_cell.value = cell.value

            if cell.has_style:
                target_cell.font = copy(cell.font)
                target_cell.border = copy(cell.border)
                target_cell.fill = copy(cell.fill)
                target_cell.number_format = cell.number_format
                target_cell.alignment = copy(cell.alignment)

    # Copy column dimensions
    for col_letter, col_dim in source_sheet.column_dimensions.items():
        target_sheet.column_dimensions[col_letter].width = col_dim.width

    # Copy row dimensions
    for row_num, row_dim in source_sheet.row_dimensions.items():
        target_sheet.row_dimensions[row_num].height = row_dim.height
