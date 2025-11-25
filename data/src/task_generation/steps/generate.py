"""Generation - Generate initial tasks from preprocessed materials."""

import json
from pathlib import Path

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.benchmark_api.helpers import cleanup_existing_tasks, start_benchmark_run
from data.src.core.config import POLL_INTERVAL_SECONDS
from data.src.core.download import download_batch_outputs, download_run_details
from data.src.core.utils.logger import setup_logger
from data.src.core.utils.monitor import wait_for_run_completion

logger = setup_logger("generate")

TAG_GENERATION = "generation"


async def run_generate(
    api_client: BenchmarkAPIClient,
    step0_dir: Path,
    step1_dir: Path,
    generation_prompt: str,
    tag_source: str,
    model: str,
    agent_mode: str,
    generation_repeat_count: int,
) -> dict:
    """Generate initial tasks from preprocessed materials.

    Args:
        api_client: Benchmark API client
        step0_dir: Input directory with preprocessed tasks
        step1_dir: Output directory for generated tasks
        generation_prompt: Prompt to use for generation
        tag_source: Source-specific tag for API
        model: Model to use for generation
        agent_mode: Agent mode to use
        generation_repeat_count: Number of times to repeat generation

    Returns:
        dict with keys:
            - run_id: str run ID
            - tasks_processed: int number of tasks processed

    Raises:
        FileNotFoundError: If step0_dir doesn't exist
        ValueError: If no tasks uploaded successfully
    """
    logger.info("=" * 80)
    logger.info("STEP 1: Initial Generation")
    logger.info("=" * 80)

    if not step0_dir.exists():
        raise FileNotFoundError(f"Preprocessed directory not found: {step0_dir}")

    tags_generation = [TAG_GENERATION, tag_source]

    # Pre-cleanup: Delete existing tasks with same tags
    await cleanup_existing_tasks(api_client, tags_generation)

    # Upload phase: Collect task directories from preprocessed output
    logger.info("Upload phase: Collecting task directories...")
    all_task_dirs = [d for d in step0_dir.iterdir() if d.is_dir()]

    upload_params = []
    for task_dir in all_task_dirs:
        task_name = task_dir.name

        # Find init file (prefer *init*.xlsx, fallback to any .xlsx)
        init_files = list(task_dir.glob("*init*.xlsx"))
        if not init_files:
            logger.debug(f"Skipping {task_name} - no xlsx file found")
            continue
        init_file = init_files[0]
        initial_file = init_file.read_bytes()

        supplementary_files = [
            (f.name, f.read_bytes()) for f in task_dir.glob("*") if f.is_file() and f != init_file
        ]

        # Add to upload params (task_name already sanitized by preprocessor)
        params = {
            "task_id": task_name,
            "initial_file": initial_file,
            "user_query": generation_prompt,
            "tags": tags_generation,
        }

        if supplementary_files:
            params["supplementary_files"] = supplementary_files
        upload_params.append(params)

    logger.info(f"Found {len(upload_params)} valid tasks")

    # Upload tasks batch
    result = await api_client.create_tasks_batch(upload_params)
    uploaded_task_ids = result["created_ids"]
    errors = result["errors"]

    if errors:
        logger.warning(f"Failed to upload {len(errors)} tasks")

    if not uploaded_task_ids:
        raise ValueError("No tasks uploaded successfully")

    logger.info(f"Uploaded {len(uploaded_task_ids)} tasks")

    # Start benchmark with uploaded task IDs
    task_ids_dict = dict.fromkeys(uploaded_task_ids, generation_repeat_count)
    run_id = await start_benchmark_run(api_client, model, agent_mode, task_ids_dict)

    logger.info(f"Started generation run: {run_id}")

    # Wait for completion
    await wait_for_run_completion(
        api_client=api_client, run_id=run_id, poll_interval=POLL_INTERVAL_SECONDS
    )

    # Download outputs
    step1_dir.mkdir(parents=True, exist_ok=True)
    await download_batch_outputs(run_id=run_id, output_path=str(step1_dir), api_client=api_client)

    # Download run details (metadata and queries)
    logger.info("Downloading run details (metadata and queries)...")
    details_result = await download_run_details(
        run_id=run_id, output_path=str(step1_dir), api_client=api_client
    )

    # Save metadata
    metadata = {"run_id": run_id, "step": "generation"}
    with open(step1_dir / "_metadata.json", "w") as f:
        json.dump(metadata, f, indent=2)

    # Cleanup: Delete uploaded tasks
    await cleanup_existing_tasks(api_client, tags_generation)

    logger.info(f"Step 1 complete. Outputs: {step1_dir}")

    return {
        "run_id": run_id,
        "tasks_processed": details_result["tasks_processed"],
    }


if __name__ == "__main__":
    """
    Example usage: Generate tasks from preprocessed mentis.

    uv run -m src.task_generation.steps.generate
    """
    import asyncio

    from data.src.core.benchmark_api.client import BenchmarkAPIClient
    from data.src.core.config import (
        BENCHMARK_API_URL,
        DEFAULT_MODEL,
        SIMPLE_ACTION_AGENT_MODE,
        get_benchmark_api_key,
    )
    from data.src.task_generation.prompts_generation import MENTIS_PROMPT

    async def main():
        path = "data/generated/mentis_v0"
        step0_dir = Path(f"{path}/step0_preprocessed")
        step1_dir = Path(f"{path}/step1_generation")

        async with BenchmarkAPIClient(
            base_url=BENCHMARK_API_URL, auth_token=get_benchmark_api_key()
        ) as api_client:
            result = await run_generate(
                api_client=api_client,
                step0_dir=step0_dir,
                step1_dir=step1_dir,
                generation_prompt=MENTIS_PROMPT,
                tag_source="mentis",
                model=DEFAULT_MODEL,
                agent_mode=SIMPLE_ACTION_AGENT_MODE,
                generation_repeat_count=1,
            )
            print(f"\nGeneration result: {result}")

    asyncio.run(main())
