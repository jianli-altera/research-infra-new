"""Task Labeling - Assign domain labels to tasks using agent classification."""

import json
import re
from pathlib import Path

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.benchmark_api.helpers import cleanup_existing_tasks, start_benchmark_run
from data.src.core.config import POLL_INTERVAL_SECONDS
from data.src.core.utils.logger import setup_logger
from data.src.core.utils.monitor import wait_for_run_completion
from data.src.task_labeling.extraction import extract_and_save_labeling_per_task

logger = setup_logger("label")

TAG_LABELING = "labeling"


def extract_xml_tag_content(output_text: str, tag_name: str) -> str | None:
    """Extract content from XML tags in agent output.

    Args:
        output_text: Agent output text
        tag_name: XML tag name to extract (without brackets)

    Returns:
        Content inside the tags (stripped), or None if not found
    """
    pattern = rf"<{tag_name}>(.*?)</{tag_name}>"
    match = re.search(pattern, output_text, re.DOTALL | re.IGNORECASE)

    if not match:
        return None

    return match.group(1).strip()


def extract_labels_from_output(output_text: str) -> list[str]:
    """Extract labels from agent output text.

    Looks for labels in <labels>...</labels> XML tags.
    Labels can be comma-separated or newline-separated.

    Args:
        output_text: Agent output text containing labels

    Returns:
        List of deduplicated labels
    """
    labels_text = extract_xml_tag_content(output_text, "labels")

    if not labels_text:
        logger.warning("No <labels> tags found in output")
        return []

    # Split by both newlines and commas, clean up
    labels = []
    for item in re.split(r"[,\n]", labels_text):
        item = item.strip()
        if item:
            labels.append(item)

    # Deduplicate while preserving order
    seen = set()
    deduplicated = []
    for label in labels:
        if label not in seen:
            seen.add(label)
            deduplicated.append(label)

    logger.debug(f"Extracted {len(deduplicated)} unique labels")
    return deduplicated


def extract_difficulty_from_output(output_text: str) -> int | None:
    """Extract difficulty from agent output text.

    Looks for difficulty in <difficulty>...</difficulty> XML tags.

    Args:
        output_text: Agent output text containing difficulty

    Returns:
        Difficulty integer (1-10), or None if not found or invalid
    """
    difficulty_text = extract_xml_tag_content(output_text, "difficulty")

    if not difficulty_text:
        logger.warning("No <difficulty> tags found in output")
        return None

    try:
        difficulty = int(difficulty_text)
        if 1 <= difficulty <= 10:
            return difficulty
        else:
            logger.warning(f"Difficulty {difficulty} out of range (1-10)")
            return None
    except ValueError:
        logger.warning(f"Invalid difficulty value: {difficulty_text}")
        return None


def extract_prompt_from_output(output_text: str) -> str | None:
    """Extract prompt from agent output text.

    Looks for prompt in <prompt>...</prompt> XML tags.

    Args:
        output_text: Agent output text containing prompt

    Returns:
        Prompt text, or None if not found
    """
    prompt_text = extract_xml_tag_content(output_text, "prompt")

    if not prompt_text:
        logger.warning("No <prompt> tags found in output")
        return None

    return prompt_text


async def run_label(
    api_client: BenchmarkAPIClient,
    input_dir: Path,
    output_dir: Path,
    labeling_prompt: str,
    tag_source: str,
    model: str,
    agent_mode: str,
    run_id: str | None = None,
) -> dict:
    """Assign domain labels to tasks using agent classification.

    Args:
        api_client: Benchmark API client
        input_dir: Input directory with task files (init.xlsx)
        output_dir: Output directory for labeling results
        labeling_prompt: Prompt to use for labeling
        tag_source: Source-specific tag for API
        model: Model to use for labeling
        agent_mode: Agent mode to use

    Returns:
        dict with keys:
            - run_id: str run ID
            - tasks_processed: int number of tasks processed
            - metadata_by_task: dict mapping task_id to extracted metadata (labels, difficulty, prompt)

    Raises:
        FileNotFoundError: If input_dir doesn't exist
        ValueError: If no tasks uploaded successfully
    """
    logger.info("=" * 80)
    logger.info("TASK LABELING")
    logger.info("=" * 80)

    if not input_dir.exists():
        raise FileNotFoundError(f"Input directory not found: {input_dir}")

    tags_labeling = [TAG_LABELING, tag_source]

    # Pre-cleanup: Delete existing tasks with same tags
    await cleanup_existing_tasks(client=api_client, tags=tags_labeling)
    await cleanup_existing_tasks(client=api_client, tags=tags_labeling)

    if not run_id:
        logger.info(f"Using existing run: {run_id}")

        # Upload phase: Collect task directories from input
        logger.info("Upload phase: Collecting task directories...")
        all_task_dirs = [d for d in input_dir.iterdir() if d.is_dir()]

        upload_params = []
        for task_dir in all_task_dirs:
            task_name = task_dir.name

            # Check for init.xlsx and golden.xlsx (both required)
            init_file = task_dir / "init.xlsx"
            golden_file = task_dir / "golden.xlsx"

            if not init_file.exists():
                logger.debug(f"Skipping {task_name} - init.xlsx not found")
                continue

            if not golden_file.exists():
                logger.debug(f"Skipping {task_name} - golden.xlsx not found")
                continue

            initial_file = init_file.read_bytes()
            supplementary_files = [(golden_file.name, golden_file.read_bytes())]

            # Add to upload params
            upload_params.append(
                {
                    "task_id": task_name,
                    "initial_file": initial_file,
                    "user_query": labeling_prompt,
                    "tags": tags_labeling,
                    "supplementary_files": supplementary_files,
                }
            )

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

        # Start benchmark with uploaded task IDs (single run per task)
        task_ids_dict = dict.fromkeys(uploaded_task_ids, 1)
        run_id = await start_benchmark_run(
            client=api_client,
            task_ids_dict=task_ids_dict,
            model=model,
            agent_mode=agent_mode,
        )

        logger.info(f"Started labeling run: {run_id}")

        # Wait for completion
        await wait_for_run_completion(
            api_client=api_client, run_id=run_id, poll_interval=POLL_INTERVAL_SECONDS
        )

    # Download outputs
    # output_dir.mkdir(parents=True, exist_ok=True)
    # await download_batch_outputs(run_id=run_id, output_path=str(output_dir), api_client=api_client)

    # Extract metadata from agent outputs (_analysis sheet in output.xlsx)
    logger.info("Extracting metadata from agent outputs...")

    metadata_by_task = extract_and_save_labeling_per_task(output_dir)

    # Save labeling results metadata
    metadata = {
        "run_id": run_id,
        "step": "labeling",
        "metadata_by_task": metadata_by_task,
    }
    with open(output_dir / "_labeling_metadata.json", "w") as f:
        json.dump(metadata, f, indent=2)

    # Cleanup: Delete uploaded tasks
    await cleanup_existing_tasks(api_client, tags_labeling)
    logger.info(f"Labeling complete. Outputs: {output_dir}")


if __name__ == "__main__":
    """
    Example usage: Label tasks from preprocessed directory.

    uv run -m src.task_labeling.label
    """
    import asyncio

    from data.src.core.benchmark_api.client import BenchmarkAPIClient
    from data.src.core.config import (
        BENCHMARK_API_URL,
        DEFAULT_MODEL,
        SIMPLE_ACTION_AGENT_MODE,
        get_benchmark_api_key,
    )
    from data.src.task_labeling.prompts import LABELING_PROMPT

    async def main():
        # Example: Label tasks from a preprocessed directory
        path = "data/good_runs"
        input_dir = Path(f"{path}/2025_1030_aggregated")
        output_dir = Path(f"{path}/2025_1030_aggregated_labeling_output")
        run_id = "benchmark_20251111_054640_52a8afe1"

        async with BenchmarkAPIClient(
            base_url=BENCHMARK_API_URL, auth_token=get_benchmark_api_key()
        ) as api_client:
            result = await run_label(
                api_client=api_client,
                input_dir=input_dir,
                output_dir=output_dir,
                labeling_prompt=LABELING_PROMPT,
                tag_source="peter_labeling",
                model=DEFAULT_MODEL,
                agent_mode=SIMPLE_ACTION_AGENT_MODE,
                run_id=run_id,
            )
            print(f"\nLabeling result: {result}")
            print(f"\nMetadata extracted for {len(result['metadata_by_task'])} tasks:")
            for task_id, metadata in result["metadata_by_task"].items():
                print(f"  {task_id}: {metadata}")

    asyncio.run(main())
