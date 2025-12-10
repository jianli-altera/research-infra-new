#!/usr/bin/env python3
"""Verify all Excel files in a folder against a golden file."""

from pathlib import Path

import numpy as np
from data.src.core.utils.logger import setup_logger
from data.src.core.verification.verifier_accuracy import verify_accuracy
from data.src.core.verification.verifier_hardcodes import verify as verify_hardcodes

logger = setup_logger(__name__)


def verify_folder(
    task_folder: str,
    output_folder: str,
) -> None:
    """Verify all Excel files in output_folder against golden file in task_folder.

    Args:
        task_folder: Folder containing *init*.xlsx and *golden*.xlsx files
        output_folder: Folder containing output Excel files to verify
    """
    task_folder = Path(task_folder)
    output_folder = Path(output_folder)

    if not task_folder.exists():
        logger.error(f"Task folder does not exist: {task_folder}")
        return

    if not output_folder.exists():
        logger.error(f"Output folder does not exist: {output_folder}")
        return

    # Find input and golden files
    input_files = list(task_folder.glob("*init*.xlsx"))
    golden_files = list(task_folder.glob("*golden*.xlsx"))

    if not input_files:
        logger.error(f"No *init*.xlsx file found in {task_folder}")
        return
    if not golden_files:
        logger.error(f"No *golden*.xlsx file found in {task_folder}")
        return

    input_path = input_files[0]
    golden_path = golden_files[0]

    # Create verified subfolder
    verified_folder = output_folder / "verified"
    verified_folder.mkdir(exist_ok=True)

    # Find all Excel files in output folder (excluding ooxml files)
    excel_files = list(output_folder.glob("*.xlsx"))
    excel_files = [f for f in excel_files if f.is_file() and "ooxml" not in f.name.lower()]

    if not excel_files:
        logger.error(f"No Excel files found in {output_folder}")
        return

    # Verify each file
    results = []
    for excel_file in excel_files:
        accuracy_score = None
        hardcodes_score = None

        try:
            accuracy_score = verify_accuracy(
                input_path=str(input_path),
                golden_path=str(golden_path),
                agent_path=str(excel_file),
                color_output=True,
            )

            # Move the colored accuracy output to verified subfolder
            colored_accuracy = excel_file.parent / "output_colored_accuracy.xlsx"
            if colored_accuracy.exists():
                new_name = verified_folder / f"{excel_file.stem}_colored_accuracy.xlsx"
                colored_accuracy.rename(new_name)

        except Exception as e:
            logger.error(f"Error in accuracy verification for {excel_file.name}: {e}")

        try:
            hardcodes_score = verify_hardcodes(
                input_path=str(input_path),
                golden_path=str(golden_path),
                agent_path=str(excel_file),
                color_output=False,
            )
        except Exception as e:
            logger.error(f"Error in hardcodes verification for {excel_file.name}: {e}")

        results.append((excel_file.name, accuracy_score, hardcodes_score))

    # Print summary sorted by accuracy score (highest to lowest)
    logger.info("\n" + "=" * 80)
    logger.info("VERIFICATION SUMMARY")
    logger.info("=" * 80)

    # Sort results: successful ones by accuracy score (descending), then errors at the end
    successful = [(f, acc, hc) for f, acc, hc in results if acc is not None]
    errors = [(f, acc, hc) for f, acc, hc in results if acc is None]
    successful.sort(key=lambda x: x[1], reverse=True)

    logger.info(f"{'Filename':<45} {'Accuracy':>10} {'Hardcodes':>10}")
    logger.info("-" * 80)

    for filename, accuracy_score, hardcodes_score in successful + errors:
        # Strip everything after "_init" for cleaner display
        display_name = filename.split("_init")[0]
        acc_str = f"{accuracy_score:.3f}" if accuracy_score is not None else "ERROR"
        hc_str = (
            f"{hardcodes_score:.3f}"
            if hardcodes_score is not None
            else "N/A"
            if accuracy_score is not None
            else "ERROR"
        )
        logger.info(f"{display_name:<45} {acc_str:>10} {hc_str:>10}")

    # Calculate statistics
    logger.info("-" * 80)

    # Accuracy statistics
    accuracy_scores = [acc for _, acc, _ in results if acc is not None]
    if accuracy_scores:
        acc_median = np.median(accuracy_scores)
        acc_std = np.std(accuracy_scores)
        logger.info(f"{'Accuracy Stats:':<45} {'Median':>10} {'Std':>10}")
        logger.info(f"{'':<45} {acc_median:>10.3f} {acc_std:>10.3f}")
    else:
        logger.info(f"{'Accuracy Stats:':<45} {'N/A':>10} {'N/A':>10}")

    # Hardcodes statistics
    hardcodes_scores = [hc for _, _, hc in results if hc is not None]
    if hardcodes_scores:
        hc_median = np.median(hardcodes_scores)
        hc_std = np.std(hardcodes_scores)
        logger.info(f"{'Hardcodes Stats:':<45} {hc_median:>10.3f} {hc_std:>10.3f}")
    else:
        logger.info(f"{'Hardcodes Stats:':<45} {'N/A':>10} {'N/A':>10}")


if __name__ == "__main__":
    # Configure these variables
    task_directory = Path(
        "/Users/user/Documents/GitHub/shortcut-data/data/sources/release/Old/pv_v2_1"
    )
    task_folder = task_directory / "v21_12_month_projection_only_advanced_financial_model_10_year"
    output_folder = Path("/Users/user/Downloads/2025-12-10")

    verify_folder(task_folder=task_folder, output_folder=output_folder)
