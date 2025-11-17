#!/usr/bin/env python3
"""
Run golden vs golden verification to visualize init->golden diffs.

This script runs all verifiers with golden.xlsx as both the target and agent output,
generating colored diff files that show what changes should be made to init.xlsx
to reach the correct solution.

This should be run once per unique task, not per run.
"""

import argparse
import warnings
from pathlib import Path

from data.src.core.utils.logger import setup_logger
from data.src.core.verification.verifier_accuracy import verify_accuracy
from data.src.core.verification.verifier_hardcodes import verify as verify_hardcodes
from data.src.core.verification.verifier_overwriting import verify as verify_overwriting
from data.src.core.verification.verifier_placement import verify as verify_placement

# Suppress openpyxl warnings
warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl.reader.drawings")
warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl.worksheet._reader")

logger = setup_logger("golden_verification")

API_BASE = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
DEFAULT_OUTPUT_BASE = Path("data/verified_runs")

# Define all verifiers
AVAILABLE_VERIFIERS = {
    "accuracy": verify_accuracy,
    "hardcodes": verify_hardcodes,
    "overwriting": verify_overwriting,
    "placement": verify_placement,
}

VERIFIERS = {
    # "accuracy": verify_accuracy,
    "hardcodes": verify_hardcodes,
    "overwriting": verify_overwriting,
    "placement": verify_placement,
}


def find_task_directories(tasks_dir: Path) -> list[Path]:
    """
    Find all task directories in the given base directory.

    Args:
        tasks_dir: Base directory containing task folders

    Returns:
        List of task directory paths
    """
    task_dirs = []

    for item in tasks_dir.iterdir():
        if item.is_dir() and not item.name.startswith("."):
            # Check if directory contains init.xlsx and golden.xlsx
            init_path = item / "init.xlsx"
            golden_path = item / "golden.xlsx"

            if init_path.exists() and golden_path.exists():
                task_dirs.append(item)

    logger.info(f"Found {len(task_dirs)} task directories with init.xlsx and golden.xlsx")
    return task_dirs


def run_golden_verification_for_task(
    task_dir: Path,
    color_output: bool = False,
) -> None:
    """
    Run golden verification for a single task.

    Args:
        task_dir: Directory containing init.xlsx and golden.xlsx
        color_output: Whether to generate colored Excel output files
    """
    task_id = task_dir.name
    init_path = task_dir / "init.xlsx"
    golden_path = task_dir / "golden.xlsx"

    logger.info(f"Running golden verification for: {task_id}")

    for verifier_name, verifier_func in VERIFIERS.items():
        try:
            # Run verifier with golden as "agent output" to get colored diff of init->golden
            verifier_func(
                input_path=str(init_path),
                golden_path=str(golden_path),
                agent_path=str(golden_path),  # Use golden as agent output
                color_output=color_output,
            )
            logger.debug(f"{task_id} - {verifier_name}: golden comparison generated")

        except Exception as e:
            logger.error(f"Golden comparison {verifier_name} failed for {task_id}: {e}")


def main(
    tasks_dir: Path,
    color_output: bool = False,
):
    """
    Main entry point.

    Args:
        tasks_dir: Directory containing task folders (with init.xlsx and golden.xlsx)
        color_output: Whether to generate colored Excel files for each verifier (default: False)
    """
    # Validate tasks directory
    if not tasks_dir.exists():
        logger.error(f"Tasks directory not found: {tasks_dir}")
        return

    logger.info("=" * 80)
    logger.info("Running golden verification on all tasks")
    logger.info(f"Tasks directory: {tasks_dir}")
    logger.info(f"Color output: {color_output}")
    logger.info("=" * 80)

    # Find all task directories
    task_dirs = find_task_directories(tasks_dir)

    if not task_dirs:
        logger.error("No task directories found. Exiting.")
        return

    # Run golden verification for each task
    total_tasks = len(task_dirs)
    completed = 0

    for task_dir in task_dirs:
        run_golden_verification_for_task(task_dir, color_output=color_output)
        completed += 1

        if completed % 10 == 0 or completed == total_tasks:
            logger.info(f"Progress: {completed}/{total_tasks} tasks completed")

    logger.info("=" * 80)
    logger.info("Golden verification complete!")
    logger.info(f"  Total tasks: {total_tasks}")
    logger.info("=" * 80)


if __name__ == "__main__":
    """
    Example usage:
        uv run python scripts/api/run_golden_verification.py --tasks-dir data/sources/programmatically_verifiable_tasks --color-output
    """

    parser = argparse.ArgumentParser(
        description="Run golden vs golden verification to visualize init->golden diffs"
    )
    parser.add_argument(
        "--tasks-dir",
        type=Path,
        required=True,
        help="Directory containing task folders (e.g., data/sources/programmatically_verifiable_tasks)",
    )
    parser.add_argument(
        "--color-output",
        action="store_true",
        default=False,
        help="Generate colored Excel files for each verifier (default: False)",
    )

    args = parser.parse_args()

    main(
        tasks_dir=args.tasks_dir,
        color_output=args.color_output,
    )
