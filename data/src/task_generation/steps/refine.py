"""Refinement - Refine tasks for verifiability."""

import json
from pathlib import Path

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.benchmark_api.helpers import cleanup_existing_tasks, start_benchmark_run
from data.src.core.config import POLL_INTERVAL_SECONDS, PREFIX_REFINEMENT
from data.src.core.download import download_batch_outputs, download_run_details
from data.src.core.utils.logger import setup_logger
from data.src.core.utils.monitor import wait_for_run_completion
from data.src.task_generation.prompts_refinement import REFINE_PV_PROMPT

logger = setup_logger("refine")

TAG_REFINEMENT = "refinement"


async def run_refine(
    api_client: BenchmarkAPIClient,
    step1_dir: Path,
    step2_dir: Path,
    tag_source: str,
    model: str,
    agent_mode: str,
) -> dict:
    """Refine tasks for verifiability.

    Args:
        api_client: Benchmark API client
        step1_dir: Input directory with generated tasks from Step 1
        step2_dir: Output directory for refined tasks
        tag_source: Source-specific tag for API
        model: Model to use for refinement
        agent_mode: Agent mode to use

    Returns:
        dict with keys:
            - run_id: str run ID
            - tasks_processed: int number of tasks processed

    Raises:
        FileNotFoundError: If step1_dir doesn't exist
        ValueError: If no tasks uploaded successfully
    """
    logger.info("=" * 80)
    logger.info("STEP 2: Verifiability Refinement")
    logger.info("=" * 80)

    if not step1_dir.exists():
        raise FileNotFoundError(f"Step 1 output not found: {step1_dir}")

    tags_refinement = [TAG_REFINEMENT, tag_source]

    # Pre-cleanup: Delete existing tasks with same tags
    await cleanup_existing_tasks(api_client, tags_refinement)

    # Upload phase: Collect outputs from step 1
    logger.info("Upload phase: Collecting step 1 outputs...")
    task_dirs = [d for d in step1_dir.iterdir() if d.is_dir()]

    upload_params = []
    for task_dir in task_dirs:
        task_name = task_dir.name

        # Find init file (output from step 1)
        init_files = list(task_dir.glob("*init*.xlsx"))
        if not init_files:
            logger.debug(f"Skipping {task_name} - no init file found")
            continue
        init_file = init_files[0]

        # Read init file
        with open(init_file, "rb") as f:
            initial_file = f.read()

        # Add to upload params with refinement prefix (task_name already sanitized)
        params = {
            "task_id": f"{PREFIX_REFINEMENT}{task_name}",
            "initial_file": initial_file,
            "user_query": REFINE_PV_PROMPT,
            "tags": tags_refinement,
        }
        upload_params.append(params)

    logger.info(f"Found {len(upload_params)} tasks from step 1")

    # Upload tasks batch
    result = await api_client.create_tasks_batch(upload_params)
    uploaded_task_ids = result["created_ids"]
    errors = result["errors"]

    if errors:
        logger.warning(f"Failed to upload {len(errors)} tasks")

    if not uploaded_task_ids:
        raise ValueError("No tasks uploaded successfully")

    logger.info(f"Uploaded {len(uploaded_task_ids)} tasks")

    # Start benchmark
    task_ids_dict = dict.fromkeys(uploaded_task_ids, 1)
    run_id = await start_benchmark_run(api_client, task_ids_dict, model, agent_mode)

    logger.info(f"Started refinement run: {run_id}")

    # Wait for completion
    await wait_for_run_completion(
        api_client=api_client, run_id=run_id, poll_interval=POLL_INTERVAL_SECONDS
    )

    # Download outputs
    step2_dir.mkdir(parents=True, exist_ok=True)
    await download_batch_outputs(run_id=run_id, output_path=str(step2_dir), api_client=api_client)

    # Download run details (metadata and queries)
    logger.info("Downloading run details (metadata and queries)...")
    details_result = await download_run_details(
        run_id=run_id, output_path=str(step2_dir), api_client=api_client
    )
    logger.info(f"Run details: {details_result['tasks_processed']} processed, ")

    # Strip "refinement_" prefix from downloaded directories
    for task_dir in step2_dir.iterdir():
        if task_dir.is_dir() and task_dir.name.startswith(PREFIX_REFINEMENT):
            new_name = task_dir.name[len(PREFIX_REFINEMENT) :]
            new_path = step2_dir / new_name
            task_dir.rename(new_path)
            logger.debug(f"Renamed {task_dir.name} -> {new_name}")

    # Save metadata
    metadata = {"run_id": run_id, "step": "refinement"}
    with open(step2_dir / "_metadata.json", "w") as f:
        json.dump(metadata, f, indent=2)

    # Cleanup: Delete uploaded tasks
    await cleanup_existing_tasks(api_client, tags_refinement)

    logger.info(f"Step 2 complete. Outputs: {step2_dir}")

    return {
        "run_id": run_id,
        "tasks_processed": details_result["tasks_processed"],
    }


if __name__ == "__main__":
    """
    Example usage: Refine generated tasks for verifiability.

    uv run -m src.task_generation.steps.refine
    """
    import asyncio

    from data.src.core.benchmark_api.client import BenchmarkAPIClient
    from data.src.core.config import (
        BENCHMARK_API_URL,
        DEFAULT_MODEL,
        SIMPLE_ACTION_AGENT_MODE,
        get_benchmark_api_key,
    )

    async def main():
        path = "data/generated/big_models_20251030"
        step1_dir = Path(f"{path}/step1_generation")
        step2_dir = Path(f"{path}/step2_refinement")

        async with BenchmarkAPIClient(
            base_url=BENCHMARK_API_URL, auth_token=get_benchmark_api_key()
        ) as api_client:
            result = await run_refine(
                api_client=api_client,
                step1_dir=step1_dir,
                step2_dir=step2_dir,
                tag_source="big_models",
                model=DEFAULT_MODEL,
                agent_mode=SIMPLE_ACTION_AGENT_MODE,
            )
            print(f"\nRefinement result: {result}")

    asyncio.run(main())
