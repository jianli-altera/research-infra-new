"""Verification helpers for SpreadsheetBench tasks."""

import csv
import json
import re
from pathlib import Path

from data.src.core.utils.logger import setup_logger
from data.src.spreadsheetbench.verifier_spreadsheetbench import verify_binary

logger = setup_logger("verification")


def find_agent_output(task_dir: Path) -> Path | None:
    """Find agent output file (init files only, excluding colored)."""
    init_files = [f for f in task_dir.glob("*init*.xlsx") if not f.name.startswith("~$")]
    return init_files[0] if init_files else None


def find_golden_file(golden_dir: Path) -> Path | None:
    """Find golden file (prefer non-ooxml)."""
    all_xlsx = [f for f in golden_dir.glob("*.xlsx") if not f.name.startswith("~$")]
    golden_files = [
        f for f in all_xlsx if "golden" in f.name.lower() and "ooxml" not in f.name.lower()
    ]
    return golden_files[0] if golden_files else None


def find_init_file(golden_dir: Path) -> Path | None:
    """Find init file (prefer non-ooxml)."""
    all_xlsx = [f for f in golden_dir.glob("*.xlsx") if not f.name.startswith("~$")]
    init_files = [f for f in all_xlsx if "init" in f.name.lower() and "ooxml" not in f.name.lower()]
    return init_files[0] if init_files else None


def normalize_task_id(task_id: str) -> str:
    """Normalize task ID (remove DISCARD_ prefix and _run_X suffix)."""
    if task_id.lower().startswith("discard_"):
        task_id = task_id[8:]
    return re.sub(r"_run_\d+$", "", task_id)


def cleanup_ooxml_files(step1_dir: Path) -> None:
    """Delete all ooxml files before verification."""
    logger.info("Cleaning up ooxml files before verification...")
    ooxml_files = list(step1_dir.rglob("*ooxml*"))
    for ooxml_file in ooxml_files:
        try:
            ooxml_file.unlink()
            logger.debug(f"Deleted: {ooxml_file}")
        except Exception as e:
            logger.warning(f"Failed to delete {ooxml_file}: {e}")
    if ooxml_files:
        logger.info(f"Deleted {len(ooxml_files)} ooxml files")


def load_ssb_dataset() -> dict[str, dict]:
    """Load SpreadsheetBench dataset from JSON file.

    Returns:
        Dict mapping task ID (str) to task metadata (dict)
    """
    dataset_path = Path(__file__).parent / "spreadsheetbench_dataset.json"
    with open(dataset_path) as f:
        tasks_list = json.load(f)
        ssb_dataset = {str(task["id"]): task for task in tasks_list}
    logger.info(f"Loaded {len(ssb_dataset)} tasks from SSB dataset")
    return ssb_dataset


def verify_single_task(
    task_dir: Path, source_dir: Path, ssb_dataset: dict[str, dict]
) -> tuple[bool, float | None]:
    """Verify a single task output against golden file.

    Args:
        task_dir: Directory containing agent output
        source_dir: Directory containing golden files
        ssb_dataset: SpreadsheetBench dataset dict

    Returns:
        Tuple of (success, score) where success is True if verification ran,
        score is the verification score (0.0 or 1.0) or None if verification failed
    """
    task_id = task_dir.name

    # Find agent output
    output_file = find_agent_output(task_dir)
    if not output_file:
        logger.warning(f"[{task_id}] No output file found")
        return False, None

    # Find golden files
    base_task_id = task_id.rsplit("_run_", 1)[0]
    golden_dir = source_dir / base_task_id

    if not golden_dir.exists():
        logger.warning(f"[{task_id}] No golden directory found at {golden_dir}")
        return False, None

    golden_file = find_golden_file(golden_dir)
    init_file = find_init_file(golden_dir)

    if not golden_file:
        logger.warning(f"[{task_id}] No golden file found")
        return False, None
    if not init_file:
        logger.warning(f"[{task_id}] No init file found")
        return False, None

    # Get metadata
    normalized_id = normalize_task_id(base_task_id)
    task_metadata = ssb_dataset.get(normalized_id)

    if not task_metadata:
        logger.warning(f"[{task_id}] No SSB metadata for normalized_id: {normalized_id}")
        return False, None

    # Run verification
    try:
        score = verify_binary(
            input_path=str(init_file),
            golden_path=str(golden_file),
            agent_path=str(output_file),
            task_metadata=task_metadata,
            color_output=True,
        )
        if score is not None:
            logger.info(f"[{task_id}] Score: {score}")
            return True, score
        else:
            logger.warning(f"[{task_id}] No score returned (no diffs detected)")
            return False, None
    except Exception as e:
        logger.error(f"[{task_id}] Verification failed: {e}")
        return False, None


def verify_screening_outputs(
    step1_dir: Path, source_dir: Path, ssb_dataset: dict[str, dict], output_csv: Path | None = None
) -> tuple[int, int]:
    """Run SpreadsheetBench verification on screening outputs.

    Args:
        step1_dir: Directory containing screening outputs
        source_dir: Directory containing golden files
        ssb_dataset: SpreadsheetBench dataset dict
        output_csv: Optional path to save scores CSV (task_ids as rows, runs as columns)

    Returns:
        Tuple of (verified_count, total_count)
    """
    task_dirs = [d for d in step1_dir.iterdir() if d.is_dir()]
    logger.info(f"Found {len(task_dirs)} task directories to verify")

    # Collect scores: {base_task_id: {run_num: score}}
    scores_by_task: dict[str, dict[int, float | None]] = {}
    verified_count = 0

    for task_dir in task_dirs:
        success, score = verify_single_task(task_dir, source_dir, ssb_dataset)
        if success:
            verified_count += 1

        # Extract base task ID and run number
        task_id = task_dir.name
        if "_run_" in task_id:
            base_task_id, run_part = task_id.rsplit("_run_", 1)
            try:
                run_num = int(run_part)
            except ValueError:
                logger.warning(f"[{task_id}] Could not parse run number from '{run_part}'")
                continue
        else:
            # No run suffix, treat as run 1
            base_task_id = task_id
            run_num = 1

        # Store score
        if base_task_id not in scores_by_task:
            scores_by_task[base_task_id] = {}
        scores_by_task[base_task_id][run_num] = score

    # Write CSV if requested
    if output_csv:
        write_scores_csv(scores_by_task, output_csv)

    return verified_count, len(task_dirs)


def write_scores_csv(scores_by_task: dict[str, dict[int, float | None]], output_path: Path) -> None:
    """Write scores to CSV with task IDs as rows and runs as columns.

    Args:
        scores_by_task: Dict mapping task_id to {run_num: score}
        output_path: Path to write CSV file
    """
    if not scores_by_task:
        logger.warning("No scores to write to CSV")
        return

    # Determine all run numbers across all tasks
    all_runs = set()
    for run_dict in scores_by_task.values():
        all_runs.update(run_dict.keys())
    run_nums = sorted(all_runs)

    # Sort task IDs
    task_ids = sorted(scores_by_task.keys())

    # Write CSV
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", newline="") as f:
        writer = csv.writer(f)

        # Header: task_id, run_1, run_2, run_3, ...
        header = ["task_id"] + [f"run_{run_num}" for run_num in run_nums]
        writer.writerow(header)

        # Rows: one per task
        for task_id in task_ids:
            row = [task_id]
            for run_num in run_nums:
                score = scores_by_task[task_id].get(run_num)
                # Format: empty string for None, otherwise the score
                row.append("" if score is None else score)
            writer.writerow(row)

    logger.info(f"Wrote scores CSV to {output_path}")
    logger.info(f"  {len(task_ids)} tasks x {len(run_nums)} runs")
