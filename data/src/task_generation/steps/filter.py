"""Filtering - Aggregate verification results and filter by threshold."""

import json
import shutil
from pathlib import Path
from typing import TypedDict

from data.src.core.config import (
    FILE_GOLDEN_DATA_ONLY,
    FILE_INIT,
    FILE_QUERY,
    PREFIX_SCREENING,
)
from data.src.core.utils.logger import setup_logger
from data.src.core.verification.verifier_accuracy import verify_accuracy

logger = setup_logger("filter")


class TaskResult(TypedDict, total=False):
    """Type for task verification results."""

    runs: list[float]
    pass_count: int
    total: int
    success_rate: float  # Added during processing (optional initially)


def run_filter(
    step2_dir: Path,
    step3_dir: Path,
    step4_dir: Path,
    step5_dir: Path,
    pass_threshold_single_run: float,
    pass_threshold_average_run: float,
) -> dict:
    """Aggregate verification results and filter by threshold.

    Args:
        step2_dir: Directory with refined tasks (for DISCARD checking)
        step3_dir: Directory with split tasks (source for copying)
        step4_dir: Directory with screening outputs (agent outputs to verify)
        step5_dir: Output directory for filtered results
        pass_threshold_single_run: Score threshold for a single run to pass
        pass_threshold_average_run: Pass rate threshold for task to be accepted

    Returns:
        dict with keys:
            - total_tasks: int number of tasks verified
            - passing_tasks: int number of tasks that passed threshold
            - failed_tasks: int number of tasks that failed threshold
            - discarded_tasks: int number of tasks marked DISCARD
            - pass_threshold_single_run: float threshold used for single runs
            - pass_threshold_average_run: float threshold used for average

    Raises:
        FileNotFoundError: If required input directories don't exist
    """
    logger.info("=" * 80)
    logger.info("STEP 5: Aggregate & Filter by Threshold")
    logger.info("=" * 80)

    if not step3_dir.exists():
        raise FileNotFoundError(f"Step 3 output (source) not found: {step3_dir}")
    if not step4_dir.exists():
        raise FileNotFoundError(f"Step 4 output (agent outputs) not found: {step4_dir}")

    # Get all tasks from step3 (these have init.xlsx and golden.xlsx)
    step3_tasks = sorted([d for d in step3_dir.iterdir() if d.is_dir()])
    logger.info(f"Found {len(step3_tasks)} tasks in step3")

    task_results: dict[str, TaskResult] = {}
    verification_errors: list[str] = []
    discard_count = 0

    # For each task in step3, find corresponding agent outputs in step4
    for task_dir in step3_tasks:
        task_name = task_dir.name

        # Check for DISCARD in query.txt (from step2)
        query_file_step2 = step2_dir / task_name / FILE_QUERY
        if query_file_step2.exists():
            query_content = query_file_step2.read_text().strip()
            if "discard" in query_content.lower():
                logger.debug(f"Skipping {task_name} - marked as DISCARD")
                discard_count += 1
                continue

        init_file = task_dir / FILE_INIT
        golden_file = task_dir / FILE_GOLDEN_DATA_ONLY

        if not init_file.exists() or not golden_file.exists():
            logger.warning(f"Skipping {task_name} - missing init or golden file")
            continue

        # Find all agent outputs for this task in step4
        # Pattern: screening_{task_name}_run_*
        agent_output_dirs = sorted(step4_dir.glob(f"{PREFIX_SCREENING}{task_name}_run_*"))

        if not agent_output_dirs:
            logger.warning(f"No agent outputs found for {task_name}")
            continue

        task_results[task_name] = {
            "runs": [],
            "pass_count": 0,
            "total": 0,
        }

        # Run verifier on each agent output
        for agent_dir in agent_output_dirs:
            # Find the agent output file (init_*.xlsx)
            agent_files = list(agent_dir.glob("init_*.xlsx"))
            if not agent_files:
                logger.warning(f"No agent output file in {agent_dir.name}")
                verification_errors.append(f"{agent_dir.name}: No output file")
                continue

            agent_file = agent_files[0]

            try:
                # Run verifier: verify_accuracy(input, golden, agent_output)
                score = verify_accuracy(
                    input_path=str(init_file),
                    golden_path=str(golden_file),
                    agent_path=str(agent_file),
                    color_output=False,
                )

                if score is None:
                    logger.warning(f"Task {task_name} in {agent_dir.name}: No diffs detected")
                    verification_errors.append(f"{agent_dir.name}: No diffs to verify")
                    continue

                task_results[task_name]["runs"].append(score)
                task_results[task_name]["total"] += 1

                if score >= pass_threshold_single_run:
                    task_results[task_name]["pass_count"] += 1

                logger.debug(f"[{task_name}] {agent_dir.name}: score={score:.3f}")

            except Exception as e:
                logger.error(f"Verification failed for {agent_dir.name}: {e}")
                verification_errors.append(f"{agent_dir.name}: {str(e)}")

    if verification_errors:
        logger.warning(f"Encountered {len(verification_errors)} verification errors")

    logger.info(f"Verified {len(task_results)} tasks")

    # Calculate pass rates and filter
    passing_tasks = []
    failed_tasks = []

    for task_name, result in task_results.items():
        success_rate = result["pass_count"] / result["total"] if result["total"] > 0 else 0
        result["success_rate"] = success_rate

        # Only include tasks with 2+ runs
        if result["total"] < 2:
            failed_tasks.append(task_name)
        elif success_rate >= pass_threshold_average_run:
            passing_tasks.append(task_name)
        else:
            failed_tasks.append(task_name)

    logger.info(f"Filtering: {len(passing_tasks)} passing, {len(failed_tasks)} failed")

    # Create output directories
    step5_dir.mkdir(parents=True, exist_ok=True)
    passing_dir = step5_dir / "passing_tasks"
    failed_dir = step5_dir / "failed_tasks"
    passing_dir.mkdir(parents=True, exist_ok=True)
    failed_dir.mkdir(parents=True, exist_ok=True)

    # Copy passing tasks from step 3
    for task_name in passing_tasks:
        src = step3_dir / task_name
        dst = passing_dir / task_name
        if src.exists():
            shutil.copytree(src, dst, dirs_exist_ok=True)

    # Copy failed tasks from step 3
    for task_name in failed_tasks:
        src = step3_dir / task_name
        dst = failed_dir / task_name
        if src.exists():
            shutil.copytree(src, dst, dirs_exist_ok=True)

    # Save results
    results_file = step5_dir / "results.json"
    with open(results_file, "w") as f:
        json.dump(task_results, f, indent=2)

    # Save summary
    summary = {
        "total_tasks": len(task_results),
        "passing_tasks": len(passing_tasks),
        "failed_tasks": len(failed_tasks),
        "discarded_tasks": discard_count,
        "pass_threshold_single_run": pass_threshold_single_run,
        "pass_threshold_average_run": pass_threshold_average_run,
    }
    summary_file = step5_dir / "summary.json"
    with open(summary_file, "w") as f:
        json.dump(summary, f, indent=2)

    logger.info(f"Step 5 complete. Outputs: {step5_dir}")
    logger.info(f"Summary: {summary}")

    return summary


if __name__ == "__main__":
    """
    Example usage: Filter screening results by pass threshold.
    
    uv run -m src.task_generation.steps.filter
    """
    path = "data/generated/big_models_20251030"
    step2_dir = Path(f"{path}/step2_refinement")
    step3_dir = Path(f"{path}/step3_split")
    step4_dir = Path(f"{path}/step4_screening")
    step5_dir = Path(f"{path}/step5_filtered")

    result = run_filter(
        step2_dir=step2_dir,
        step3_dir=step3_dir,
        step4_dir=step4_dir,
        step5_dir=step5_dir,
        pass_threshold_single_run=0.8,
        pass_threshold_average_run=0.6,
    )
    print(f"\nFilter result: {result}")
