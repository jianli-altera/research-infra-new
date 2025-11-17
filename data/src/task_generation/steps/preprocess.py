"""Preprocessing - Transform raw source materials into standardized task directories."""

from pathlib import Path

from data.src.core.utils.logger import setup_logger
from data.src.task_generation.sources_config import ResolvedSourceConfig, SourceConfig

logger = setup_logger("preprocess")


def run_preprocess(
    config: SourceConfig | ResolvedSourceConfig,
    step0_dir: Path,
) -> dict:
    """Preprocess raw source materials into standardized task directories.

    Args:
        config: Source configuration containing preprocessor and raw_dir
        step0_dir: Output directory for preprocessed tasks

    Returns:
        dict with keys:
            - success: bool indicating if preprocessing succeeded
            - tasks_created: int number of tasks created
            - errors: list of error messages

    Raises:
        FileNotFoundError: If raw source directory doesn't exist
    """
    logger.info("=" * 80)
    logger.info("STEP 0: Preprocessing")
    logger.info("=" * 80)

    raw_source_path = Path(config.raw_dir).resolve()
    if not raw_source_path.exists():
        raise FileNotFoundError(f"Raw source directory not found: {raw_source_path}")

    logger.info(f"Input: {config.raw_dir}")
    logger.info(f"Output: {step0_dir}")

    # Run preprocessor
    result = config.preprocessor(
        input_dir=config.raw_dir,
        output_dir=str(step0_dir),
    )

    if not result.get("success", True):
        logger.error("Preprocessing failed")
        return result

    logger.info(f"Preprocessing complete: {result.get('tasks_created', 0)} tasks created")
    if result.get("errors"):
        logger.warning(f"Preprocessing errors: {result['errors']}")

    logger.info(f"Step 0 complete. Outputs: {step0_dir}")

    return result


if __name__ == "__main__":
    """
    Example usage: Preprocess data source.

    uv run -m src.task_generation.steps.preprocess
    """
    from data.src.task_generation.sources_config import SourceName, get_source_config

    # Preprocess mentis source
    config = get_source_config(SourceName.MENTIS)
    step0_dir = Path("data/generated/mentis_v0/step0_preprocessed")

    result = run_preprocess(config, step0_dir)
    print(f"\nPreprocessing result: {result}")
