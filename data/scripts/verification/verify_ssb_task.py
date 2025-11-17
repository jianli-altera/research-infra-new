#!/usr/bin/env python3
"""Run binary verifier with SpreadsheetBench metadata.

Usage:
    uv run -m scripts.verification.verify_ssb_task
"""

import json
import re
from pathlib import Path

from data.src.core.utils.logger import setup_logger
from data.src.spreadsheetbench.verifier_spreadsheetbench import verify_binary

logger = setup_logger(__name__)


def extract_task_id(agent_path: str) -> str:
    """Extract task ID from agent path.

    Examples:
        4225_run_1/init_4225_run_1.xlsx -> 4225
        102-20_run_1/init_102-20_run_1.xlsx -> 102-20
    """
    path = Path(agent_path)
    # Get parent directory name (e.g., "4225_run_1")
    dir_name = path.parent.name
    # Extract task ID (everything before _run_)
    match = re.match(r"^(.+?)_run_\d+$", dir_name)
    if match:
        return match.group(1)
    raise ValueError(f"Could not extract task ID from path: {agent_path}")


def main():
    # Agent output path - edit this
    task_id = "524-2"
    agent_path = f"data/generated/ssb_verified_1115_2/step1_screening/{task_id}_run_2/init_{task_id}_run_2.xlsx"

    # Extract task ID from agent path
    task_id = extract_task_id(agent_path)
    logger.info(f"Extracted task ID: {task_id}")

    # Construct source paths
    base_dir = Path(__file__).parent.parent.parent
    source_dir = base_dir / "data" / "sources" / "ssb_verified" / task_id
    input_path = str(source_dir / f"1_{task_id}_init.xlsx")

    # Try ooxml version first, fall back to regular golden
    golden_regular = source_dir / f"1_{task_id}_golden.xlsx"
    if golden_regular.exists():
        golden_path = str(golden_regular)
    else:
        logger.error(f"Golden file not found in {source_dir}")
        return

    # Load task metadata from SpreadsheetBench dataset
    dataset_path = base_dir / "src" / "spreadsheetbench" / "spreadsheetbench_dataset.json"
    with open(dataset_path) as f:
        dataset = json.load(f)

    task_metadata = None
    for task in dataset:
        if str(task.get("id")) == task_id:
            task_metadata = task
            break

    if not task_metadata:
        logger.error(f"Task {task_id} not found in dataset")
        return

    logger.info(f"Running binary verifier on task {task_id}")
    logger.info(f"Input:  {input_path}")
    logger.info(f"Golden: {golden_path}")
    logger.info(f"Agent:  {agent_path}")
    logger.info(f"Metadata: {task_metadata}")

    # Run binary verification (SpreadsheetBench)
    binary_score = verify_binary(
        input_path=input_path,
        golden_path=golden_path,
        agent_path=agent_path,
        task_metadata=task_metadata,
        color_output=True,
    )

    if binary_score is None:
        logger.warning("Binary verification failed")
    else:
        result = "PASS" if binary_score == 1.0 else "FAIL"
        logger.info(f"Binary score: {binary_score:.3f} ({result})")
        logger.info(
            f"Colored output saved to: {Path(agent_path).parent}/output_colored_spreadsheetbench.xlsx"
        )


if __name__ == "__main__":
    main()
