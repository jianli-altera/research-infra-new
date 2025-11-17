"""Split - Split tasks into init/golden pairs."""

from pathlib import Path

from data.src.core.config import PREFIX_REFINEMENT
from data.src.core.split.splitter import split_task
from data.src.core.utils.logger import setup_logger

logger = setup_logger("split")


def run_split(
    step2_dir: Path,
    step3_dir: Path,
) -> dict:
    """Split tasks into init/golden pairs.

    Args:
        step2_dir: Input directory with refined tasks from Step 2
        step3_dir: Output directory for split tasks

    Returns:
        dict with keys:
            - success_count: int number of successfully split tasks
            - error_count: int number of tasks that failed to split
            - skipped_count: int number of tasks skipped (marked DISCARD)

    Raises:
        FileNotFoundError: If step2_dir doesn't exist
    """
    logger.info("=" * 80)
    logger.info("STEP 3: Split Init/Golden Pairs")
    logger.info("=" * 80)

    if not step2_dir.exists():
        raise FileNotFoundError(f"Step 2 output not found: {step2_dir}")

    step3_dir.mkdir(parents=True, exist_ok=True)

    # Find all task directories from step 2
    task_dirs = [d for d in step2_dir.iterdir() if d.is_dir()]

    success_count = 0
    error_count = 0
    skipped_count = 0

    for task_dir in task_dirs:
        # Strip "refinement_" prefix from directory name
        base_task_name = task_dir.name
        if base_task_name.startswith(PREFIX_REFINEMENT):
            base_task_name = base_task_name[len(PREFIX_REFINEMENT) :]

        # Check for DISCARD in query.txt
        query_file = task_dir / "query.txt"
        if query_file.exists():
            query_content = query_file.read_text().strip()
            if "discard" in query_content.lower():
                logger.debug(f"Skipping {base_task_name} - marked as DISCARD")
                skipped_count += 1
                continue

        # Find init file
        init_files = list(task_dir.glob("*init*.xlsx"))
        if not init_files:
            logger.warning(f"No init file found in {task_dir.name}")
            error_count += 1
            continue

        init_file = init_files[0]
        output_dir = step3_dir / base_task_name

        try:
            result = split_task(str(init_file), str(output_dir))
            if result["success"]:
                logger.debug(f"[{base_task_name}] Split successful")
                success_count += 1
            else:
                logger.warning(f"[{base_task_name}] Split failed")
                error_count += 1
        except Exception as e:
            logger.error(f"[{base_task_name}] Split error: {e}")
            error_count += 1

    logger.info(
        f"Step 3 complete. Success: {success_count}, Errors: {error_count}, "
        f"Skipped (DISCARD): {skipped_count}"
    )
    logger.info(f"Outputs: {step3_dir}")

    return {
        "success_count": success_count,
        "error_count": error_count,
        "skipped_count": skipped_count,
    }


if __name__ == "__main__":
    """Example usage: Split refined tasks into init/golden pairs."""
    path = "data/generated/big_models_20251030"
    step2_dir = Path(f"{path}/step2_refinement")
    step3_dir = Path(f"{path}/step3_split")

    result = run_split(step2_dir, step3_dir)
    print(f"\nSplit result: {result}")
