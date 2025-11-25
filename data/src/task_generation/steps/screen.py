"""Screening - Multi-run screening of tasks."""

import json
from pathlib import Path

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.benchmark_api.helpers import cleanup_existing_tasks, start_benchmark_run
from data.src.core.config import POLL_INTERVAL_SECONDS, PREFIX_SCREENING
from data.src.core.download import download_batch_outputs, download_run_details
from data.src.core.utils.logger import setup_logger
from data.src.core.utils.monitor import wait_for_run_completion

logger = setup_logger("screen")

TAG_SCREENING = "screening"
DEFAULT_QUERY = (
    "Complete the Excel task as specified. All directions are included in the workbook. "
    "Do not ask for any additional information, just complete the task."
)


async def run_screen(
    api_client: BenchmarkAPIClient,
    step3_dir: Path,
    step4_dir: Path,
    tag_source: str,
    model: str,
    agent_mode: str,
    screening_repeat_count: int,
) -> dict:
    """Multi-run screening of tasks.

    Args:
        api_client: Benchmark API client
        step3_dir: Input directory with split tasks from Step 3
        step4_dir: Output directory for screening results
        tag_source: Source-specific tag for API
        model: Model to use for screening
        agent_mode: Agent mode to use
        screening_repeat_count: Number of times to repeat each task

    Returns:
        dict with keys:
            - run_id: str run ID
            - tasks_processed: int number of tasks processed

    Raises:
        FileNotFoundError: If step3_dir doesn't exist
        ValueError: If no tasks uploaded successfully
    """
    logger.info("=" * 80)
    logger.info("STEP 4: Multi-Run Screening")
    logger.info("=" * 80)

    if not step3_dir.exists():
        raise FileNotFoundError(f"Step 3 output not found: {step3_dir}")

    tags_screening = [TAG_SCREENING, tag_source]

    # Pre-cleanup: Delete existing tasks with same tags
    await cleanup_existing_tasks(api_client, tags_screening)

    # Upload phase: Collect split outputs
    logger.info("Upload phase: Collecting split outputs...")
    task_dirs = [d for d in step3_dir.iterdir() if d.is_dir()]

    upload_params = []
    for task_dir in task_dirs:
        task_name = task_dir.name

        # Find init and golden files
        init_file = task_dir / "init.xlsx"
        golden_file = task_dir / "golden.xlsx"
        query_file = task_dir / "query.txt"

        if not init_file.exists():
            logger.debug(f"Skipping {task_name} - no init.xlsx found")
            continue

        # Read init file
        with open(init_file, "rb") as f:
            initial_file = f.read()

        # Read golden file if exists
        golden_file_content = None
        if golden_file.exists():
            with open(golden_file, "rb") as f:
                golden_file_content = f.read()

        # Read query file if exists
        user_query = DEFAULT_QUERY
        if query_file.exists():
            with open(query_file, encoding="utf-8") as f:
                user_query = f.read().strip()

        # Add to upload params with screening prefix (task_name already sanitized)
        params = {
            "task_id": f"{PREFIX_SCREENING}{task_name}",
            "initial_file": initial_file,
            "user_query": user_query,
            "tags": tags_screening,
        }
        if golden_file_content:
            params["golden_file"] = golden_file_content

        upload_params.append(params)

    logger.info(f"Found {len(upload_params)} tasks from step 3")

    # Upload tasks batch
    result = await api_client.create_tasks_batch(upload_params)
    uploaded_task_ids = result["created_ids"]
    errors = result["errors"]

    if errors:
        logger.warning(f"Failed to upload {len(errors)} tasks")

    if not uploaded_task_ids:
        raise ValueError("No tasks uploaded successfully")

    logger.info(f"Uploaded {len(uploaded_task_ids)} tasks")

    # Start benchmark with multiple runs
    task_ids_dict = dict.fromkeys(uploaded_task_ids, screening_repeat_count)
    run_id = await start_benchmark_run(api_client, task_ids_dict, model, agent_mode)

    logger.info(f"Started screening run: {run_id}")

    # Wait for completion
    await wait_for_run_completion(
        api_client=api_client, run_id=run_id, poll_interval=POLL_INTERVAL_SECONDS
    )

    # Download outputs
    step4_dir.mkdir(parents=True, exist_ok=True)
    await download_batch_outputs(run_id=run_id, output_path=str(step4_dir), api_client=api_client)

    # Download run details (metadata and queries)
    logger.info("Downloading run details (metadata and queries)...")
    details_result = await download_run_details(
        run_id=run_id, output_path=str(step4_dir), api_client=api_client
    )
    logger.info(f"Run details: {details_result['tasks_processed']} processed, ")

    # Save metadata with run_id for filtering step
    metadata = {"run_id": run_id, "step": "screening"}
    with open(step4_dir / "_metadata.json", "w") as f:
        json.dump(metadata, f, indent=2)

    # Cleanup: Delete uploaded tasks
    await cleanup_existing_tasks(api_client, tags_screening)

    logger.info(f"Step 4 complete. Outputs: {step4_dir}")

    return {
        "run_id": run_id,
        "tasks_processed": details_result["tasks_processed"],
    }


if __name__ == "__main__":
    """
    Example usage: Screen split tasks with multiple runs.
    
    uv run -m src.task_generation.steps.screen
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
        step3_dir = Path(f"{path}/step3_split")
        step4_dir = Path(f"{path}/step4_screening")

        async with BenchmarkAPIClient(
            base_url=BENCHMARK_API_URL, auth_token=get_benchmark_api_key()
        ) as api_client:
            result = await run_screen(
                api_client=api_client,
                step3_dir=step3_dir,
                step4_dir=step4_dir,
                tag_source="big_models",
                model=DEFAULT_MODEL,
                agent_mode=SIMPLE_ACTION_AGENT_MODE,
                screening_repeat_count=5,
            )
            print(f"\nScreening result: {result}")

    asyncio.run(main())
