"""Pipeline orchestrator for training data generation.

Coordinates the 6-step workflow:
0. Preprocessing: Standardize raw materials
1. Generation: Generate initial tasks
2. Refinement: Refine for verifiability
3. Split: Create init/golden pairs
4. Screening: Multi-run validation
5. Filtering: Apply pass rate threshold
"""

from datetime import datetime
from pathlib import Path

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL, get_benchmark_api_key
from data.src.core.utils.logger import setup_logger
from data.src.task_generation.sources_config import SourceName, get_source_config
from data.src.task_generation.steps import (
    run_filter,
    run_generate,
    run_preprocess,
    run_refine,
    run_screen,
    run_split,
)

logger = setup_logger("pipeline")


class PipelineConfig:
    """Configuration for pipeline execution."""

    # Step name to number mapping
    STEP_NAMES = {
        "preprocess": 0,
        "generate": 1,
        "refine": 2,
        "split": 3,
        "screen": 4,
        "filter": 5,
    }

    def __init__(
        self,
        source_name: SourceName,
        output_dir: str | None = None,
        auth_token: str | None = None,
        from_step: str = "preprocess",
        to_step: str = "filter",
    ):
        """Initialize pipeline configuration.

        Args:
            source_name: Name of the data source to process
            output_dir: Optional output directory path (defaults to timestamped dir)
            auth_token: Authentication token for benchmark API (defaults to BENCHMARK_API_KEY env var)
            from_step: First step to run (preprocess, generate, refine, split, screen, filter)
            to_step: Last step to run (preprocess, generate, refine, split, screen, filter)
        """
        self.source_name = source_name
        self.source_config = get_source_config(source_name)
        self.auth_token = auth_token or get_benchmark_api_key()

        # Setup output directories
        if output_dir:
            self.output_base = Path(output_dir).resolve()
        else:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.output_base = Path(f"data/generated/{source_name.value}_{timestamp}").resolve()

        self.output_base.mkdir(parents=True, exist_ok=True)

        self.step0_dir = self.output_base / "step0_preprocessed"
        self.step1_dir = self.output_base / "step1_generation"
        self.step2_dir = self.output_base / "step2_refinement"
        self.step3_dir = self.output_base / "step3_split"
        self.step4_dir = self.output_base / "step4_screening"
        self.step5_dir = self.output_base / "step5_filtered"

        # Convert step names to numbers
        from_num = self.STEP_NAMES[from_step.lower()]
        to_num = self.STEP_NAMES[to_step.lower()]

        if from_num > to_num:
            raise ValueError(f"from_step '{from_step}' must come before to_step '{to_step}'")

        # Step flags - run steps in range [from_num, to_num] inclusive
        steps_to_run = set(range(from_num, to_num + 1))

        self.skip_step0 = 0 not in steps_to_run
        self.skip_step1 = 1 not in steps_to_run
        self.skip_step2 = 2 not in steps_to_run
        self.skip_step3 = 3 not in steps_to_run
        self.skip_step4 = 4 not in steps_to_run
        self.skip_step5 = 5 not in steps_to_run


async def run_pipeline(config: PipelineConfig) -> dict:
    """Run the complete training data generation pipeline.

    Args:
        config: Pipeline configuration

    Returns:
        dict with results from all executed steps

    Raises:
        FileNotFoundError: If required input directories don't exist
        ValueError: If step execution fails
    """
    source_config = config.source_config
    results = {}

    logger.info("=" * 80)
    logger.info(f"Starting pipeline for source: {config.source_name.value}")
    logger.info(f"Output directory: {config.output_base}")
    logger.info("=" * 80)

    # ========== STEP 0: PREPROCESSING ==========
    if not config.skip_step0:
        result = run_preprocess(
            config=source_config,
            step0_dir=config.step0_dir,
        )
        results["step0"] = result

    # Verify preprocessed directory exists before continuing
    if not config.step0_dir.exists():
        raise FileNotFoundError(f"Preprocessed directory not found: {config.step0_dir}")

    # Create API client for async steps
    async with BenchmarkAPIClient(
        base_url=BENCHMARK_API_URL, auth_token=config.auth_token
    ) as client:
        # ========== STEP 1: GENERATION ==========
        if not config.skip_step1:
            result = await run_generate(
                api_client=client,
                step0_dir=config.step0_dir,
                step1_dir=config.step1_dir,
                generation_prompt=source_config.generation_prompt,
                tag_source=source_config.tag_source,
                model=source_config.model,
                agent_mode=source_config.agent_mode,
                generation_repeat_count=source_config.generation_repeat_count,
            )
            results["step1"] = result

        # ========== STEP 2: REFINEMENT ==========
        if not config.skip_step2:
            result = await run_refine(
                api_client=client,
                step1_dir=config.step1_dir,
                step2_dir=config.step2_dir,
                tag_source=source_config.tag_source,
                model=source_config.model,
                agent_mode=source_config.agent_mode,
            )
            results["step2"] = result

        # ========== STEP 3: SPLIT ==========
        if not config.skip_step3:
            result = run_split(
                step2_dir=config.step2_dir,
                step3_dir=config.step3_dir,
            )
            results["step3"] = result

        # ========== STEP 4: SCREENING ==========
        if not config.skip_step4:
            result = await run_screen(
                api_client=client,
                step3_dir=config.step3_dir,
                step4_dir=config.step4_dir,
                tag_source=source_config.tag_source,
                model=source_config.model,
                agent_mode=source_config.agent_mode,
                screening_repeat_count=source_config.screening_repeat_count,
            )
            results["step4"] = result

        # ========== STEP 5: FILTERING ==========
        if not config.skip_step5:
            result = run_filter(
                step2_dir=config.step2_dir,
                step3_dir=config.step3_dir,
                step4_dir=config.step4_dir,
                step5_dir=config.step5_dir,
                pass_threshold_single_run=source_config.pass_threshold_single_run,
                pass_threshold_average_run=source_config.pass_threshold_average_run,
            )
            results["step5"] = result

    logger.info("=" * 80)
    logger.info(f"Pipeline complete! Outputs in: {config.output_base}")
    logger.info("=" * 80)

    return results


if __name__ == "__main__":
    """CLI entry point for pipeline execution.

    Usage:
        uv run -m src.task_generation.pipeline <SOURCE_NAME>

    Examples:
        uv run -m src.task_generation.pipeline BIG_MODELS
        uv run -m src.task_generation.pipeline WSP_ACCOUNTING
        uv run -m src.task_generation.pipeline TTS_DRILLS --output-dir data/custom_run
        uv run -m src.task_generation.pipeline TTS_TASKS --from generate --to refine
        uv run -m src.task_generation.pipeline ACRE --from split --to filter
    """
    import argparse
    import asyncio

    parser = argparse.ArgumentParser(
        description="Training Data Generation Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "source_name",
        type=str,
        help="Source name (e.g., WSP_ACCOUNTING, TTS_DRILLS, TTS_TASKS, ACRE)",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Output directory (default: timestamped directory in data/generated/)",
    )
    parser.add_argument(
        "--auth-token",
        type=str,
        default=None,
        help="Authentication token for benchmark API (default: BENCHMARK_API_KEY env var)",
    )
    parser.add_argument(
        "--from",
        dest="from_step",
        type=str,
        default="preprocess",
        choices=list(PipelineConfig.STEP_NAMES.keys()),
        help="First step to run (default: preprocess)",
    )
    parser.add_argument(
        "--to",
        dest="to_step",
        type=str,
        default="filter",
        choices=list(PipelineConfig.STEP_NAMES.keys()),
        help="Last step to run (default: filter)",
    )

    args = parser.parse_args()

    # Convert source name to enum
    try:
        source_name = SourceName[args.source_name]
    except KeyError:
        available = ", ".join([s.value for s in SourceName])
        parser.error(f"Invalid source name: {args.source_name}. Available: {available}")

    # Create pipeline configuration
    try:
        config = PipelineConfig(
            source_name=source_name,
            output_dir=args.output_dir,
            auth_token=args.auth_token,
            from_step=args.from_step,
            to_step=args.to_step,
        )
    except ValueError as e:
        parser.error(str(e))

    # Run pipeline
    asyncio.run(run_pipeline(config))
