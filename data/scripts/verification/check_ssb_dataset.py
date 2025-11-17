#!/usr/bin/env python3
"""Check SpreadsheetBench dataset for missing sheet names.

Scans all tasks in data/sources/ssb/ and checks if requested sheet names
exist in both golden.xlsx and input.xlsx files.

Usage:
    uv run -m scripts.verification.check_ssb_dataset
"""

import json
import logging
from pathlib import Path

import openpyxl
import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def extract_sheet_names(task_metadata: dict, workbook) -> list[str] | None:
    """
    Extract the requested sheet names from task metadata.

    Returns:
        List of sheet names if explicitly specified, None if not specified
        (None is OK if workbook has single sheet)
        ["UNSPECIFIED"] if multiple sheets but no sheet specified
    """
    sheet_names = []

    # Check answer_position for multiple comma-separated ranges
    if "answer_position" in task_metadata:
        answer_position = task_metadata["answer_position"]
        # Split by comma to handle multiple ranges like "'Sheet1'!A1:B10,'Sheet2'!C1:D20"
        sheet_cell_ranges = answer_position.split(",")

        for sheet_cell_range in sheet_cell_ranges:
            sheet_cell_range = sheet_cell_range.strip()
            if "!" in sheet_cell_range:
                sheet_name = sheet_cell_range.split("!")[0]
                # Remove quotes if present
                sheet_name = sheet_name.strip("'")
                if sheet_name not in sheet_names:
                    sheet_names.append(sheet_name)

    # If we found sheet names from answer_position, return them
    if sheet_names:
        return sheet_names

    # Check answer_sheet field (may contain comma-separated list)
    if "answer_sheet" in task_metadata:
        answer_sheet = task_metadata["answer_sheet"]
        sheet_names = [s.strip() for s in answer_sheet.split(",")]
        return sheet_names

    # No sheet specified - check if workbook has single sheet
    if len(workbook.sheetnames) == 1:
        return None  # OK - single sheet workbook

    # Multiple sheets but no sheet specified - problematic
    return ["UNSPECIFIED"]


def check_task(task_id: str, task_dir: Path, task_metadata: dict) -> dict | None:
    """
    Check if requested sheet exists in golden.xlsx and input.xlsx.

    Returns:
        Dict with missing sheet info, or None if no issues
    """
    # Find golden and init files (format: 1_TASKID_golden.xlsx, 1_TASKID_init.xlsx)
    golden_files = list(task_dir.glob("*_golden.xlsx"))
    init_files = list(task_dir.glob("*_init.xlsx"))

    if not golden_files or not init_files:
        logger.warning(f"[{task_id}] Missing files - skipping")
        return None

    golden_path = golden_files[0]
    input_path = init_files[0]

    try:
        wb_golden = openpyxl.load_workbook(golden_path, data_only=True)
        wb_input = openpyxl.load_workbook(input_path, data_only=True)
    except Exception as e:
        logger.warning(f"[{task_id}] Failed to load workbooks: {e}")
        return None

    # Extract requested sheet names using golden workbook to check single-sheet case
    requested_sheets = extract_sheet_names(task_metadata, wb_golden)

    # If no sheet specified and single sheet workbook - this is fine
    if requested_sheets is None:
        return None

    # If unspecified but multiple sheets - log this
    if requested_sheets == ["UNSPECIFIED"]:
        return {
            "task_id": task_id,
            "requested_sheet": "UNSPECIFIED (multiple sheets available)",
            "missing_in": "N/A",
            "available_sheets_golden": ", ".join(wb_golden.sheetnames),
            "available_sheets_input": ", ".join(wb_input.sheetnames),
        }

    # Check each requested sheet
    missing_sheets = []
    for requested_sheet in requested_sheets:
        missing_in_golden = requested_sheet not in wb_golden.sheetnames
        missing_in_input = requested_sheet not in wb_input.sheetnames

        if missing_in_golden or missing_in_input:
            # Determine missing_in value
            if missing_in_golden and missing_in_input:
                missing_in = "both"
            elif missing_in_golden:
                missing_in = "golden"
            else:
                missing_in = "input"

            missing_sheets.append(
                {
                    "requested_sheet": requested_sheet,
                    "missing_in": missing_in,
                }
            )

    # If no missing sheets, return None
    if not missing_sheets:
        return None

    # Combine all missing sheets into single result
    return {
        "task_id": task_id,
        "requested_sheet": ", ".join([s["requested_sheet"] for s in missing_sheets]),
        "missing_in": ", ".join([s["missing_in"] for s in missing_sheets]),
        "available_sheets_golden": ", ".join(wb_golden.sheetnames),
        "available_sheets_input": ", ".join(wb_input.sheetnames),
    }


def main():
    # Load dataset metadata from src/spreadsheetbench
    base_dir = Path(__file__).parent.parent.parent
    dataset_path = base_dir / "src" / "spreadsheetbench" / "spreadsheetbench_dataset.json"
    with open(dataset_path) as f:
        dataset = json.load(f)

    # Convert to dict keyed by task ID
    dataset_dict = {str(task["id"]): task for task in dataset}

    # Scan all tasks in data/sources/ssb/
    ssb_dir = Path("data/sources/ssb")
    if not ssb_dir.exists():
        logger.error(f"SSB directory not found: {ssb_dir}")
        return

    results = []
    task_dirs = sorted([d for d in ssb_dir.iterdir() if d.is_dir()])

    logger.info(f"Checking {len(task_dirs)} tasks...")

    for task_dir in task_dirs:
        # Extract task ID from directory name (just the numeric ID)
        task_id = task_dir.name

        if task_id not in dataset_dict:
            logger.warning(f"[{task_id}] Not found in dataset metadata")
            continue

        task_metadata = dataset_dict[task_id]
        result = check_task(task_id, task_dir, task_metadata)

        if result:
            results.append(result)
            logger.info(
                f"[{task_id}] Sheet '{result['requested_sheet']}' missing in: {result['missing_in']}"
            )

    # Save results to CSV
    if results:
        df = pd.DataFrame(results)
        output_path = Path("data/analysis") / "ssb_missing_sheets.csv"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(output_path, index=False)
        logger.info(f"\nSaved {len(results)} results to: {output_path}")

        # Print summary
        logger.info("\nSummary:")
        logger.info(f"  Total issues found: {len(results)}")
        if "missing_in" in df.columns:
            logger.info("  Missing in:")
            for missing_type, count in df["missing_in"].value_counts().items():
                logger.info(f"    {missing_type}: {count}")
    else:
        logger.info("\nNo missing sheets found!")


if __name__ == "__main__":
    main()
