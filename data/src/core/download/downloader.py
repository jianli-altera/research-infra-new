"""Download generated outputs."""

import asyncio
import json
import re
from pathlib import Path

from ..benchmark_api.client import BenchmarkAPIClient
from ..utils.api_helpers import get_api_client
from ..utils.exceptions import APIError
from ..utils.logger import setup_logger

logger = setup_logger("generation.downloader")


async def _download_run_data(
    task_data: dict,
    output_dir: Path,
    api_client: BenchmarkAPIClient,
    verified_file_path: str | None = None,
) -> dict:
    """
    Download task files using data from run details.

    Compositional design: Simple filename, directory structure handles organization.

    Args:
        task_data: Task dict from run details response
        output_dir: Output directory path (each task has its own directory)
        api_client: API client
        verified_file_path: Optional path to verified/colored output file (overrides agent output)

    Returns:
        Result dict
    """
    task_id = task_data.get("task_id", "unknown")
    output_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Downloading task output: {task_id}")
    logger.debug(f"Output directory: {output_dir}")

    files_downloaded = []

    # Download output file if available
    # Use verified file path if provided, otherwise use agent output
    # Save as init_{dir_name}.xlsx - simple, consistent naming
    # Directory structure handles multiple runs (task_run_1/, task_run_2/, etc.)
    file_path = verified_file_path or task_data.get("output_file")

    if file_path:
        filename = f"init_{output_dir.name}.xlsx"
        output_xlsx_path = output_dir / filename

        try:
            content = await api_client.download_file(file_path)
            output_xlsx_path.write_bytes(content)
            files_downloaded.append(filename)
            file_type = "verified output" if verified_file_path else "agent output"
            logger.debug(f"Downloaded {file_type} as {filename} ({len(content)} bytes)")
        except Exception as e:
            file_type = "verified output" if verified_file_path else "agent output"
            logger.warning(f"Failed to download {file_type} file: {e}")
            raise

    logger.info(f"Successfully downloaded task: {task_id}")
    return {
        "success": True,
        "files_downloaded": files_downloaded,
        "output_dir": str(output_dir),
    }


async def download_batch_outputs(
    run_id: str,
    output_path: str,
    download_verified: bool = False,
    api_client: BenchmarkAPIClient | None = None,
) -> dict:
    """
    Download all outputs from benchmark run.

    Compositional design: Each run gets its own directory.
    No special handling for multiple runs - directory structure determines organization.

    Args:
        run_id: Benchmark run ID (e.g., benchmark_20251022_185633_908fe7a3)
        output_path: Where to download outputs (e.g., data/generated/run123/step1/)
        download_verified: If True, download verified/colored outputs instead of agent outputs
        api_client: Optional API client (will create if not provided)

    Returns:
        {
            "success": True,
            "tasks_downloaded": 10,
            "errors": []
        }
    """
    run_path = Path(output_path)
    run_path.mkdir(parents=True, exist_ok=True)

    logger.info(f"Downloading batch outputs for run: {run_id}")
    logger.info(f"Output directory: {run_path}")

    errors = []
    tasks_downloaded = 0

    async def _do_download(client: BenchmarkAPIClient):
        nonlocal errors, tasks_downloaded
        # Get run details
        try:
            run_details = await client.get_run_details(run_id)
        except APIError as e:
            logger.error(f"Failed to get run details: {e}")
            raise

        # Extract task list from run details
        tasks = run_details.get("tasks", [])
        if not tasks:
            logger.warning("No tasks found in run details")
            return {
                "success": True,
                "tasks_downloaded": 0,
                "errors": ["No tasks found in run"],
            }

        logger.info(f"Found {len(tasks)} tasks in run")

        # Get verified output paths if requested
        verified_paths = {}
        if download_verified:
            try:
                logger.info("Fetching programmatic scores for verified outputs")
                scores_data = await client.get_programmatic_scores(run_id)
                programmatic_scores = scores_data.get("programmatic_scores", [])

                # Build mapping: (task_id, trial_number) -> annotated_output_file
                for score in programmatic_scores:
                    task_id = score.get("task_id")
                    trial_number = score.get("trial_number")
                    annotated_file = score.get("annotated_output_file")

                    if task_id and trial_number and annotated_file:
                        key = (task_id, trial_number)
                        verified_paths[key] = annotated_file

                logger.info(f"Found {len(verified_paths)} verified output files")
            except Exception as e:
                logger.warning(f"Failed to get programmatic scores: {e}")
                errors.append(f"Failed to get verified outputs: {e}")

        # Download each task
        # Compositional: each task becomes its own directory
        download_tasks = []
        for task in tasks:
            task_id = task.get("task_id")

            # Use task_id as-is for directory name
            local_task_name = task_id

            # Each task gets its own directory: {output_path}/{task_name}/
            task_dir = run_path / local_task_name

            # Look up verified path if downloading verified outputs
            verified_path = None
            if download_verified:
                # Extract trial number from task data or task_id
                # The API may include trial_number in the task data, or we can infer from _run_X suffix
                trial_number = task.get("trial_number")
                if not trial_number:
                    # Try to extract from task_id suffix (e.g., "task_run_2" -> trial 2)
                    match = re.search(r"_run_(\d+)$", task_id)
                    if match:
                        trial_number = int(match.group(1))

                if trial_number:
                    # Get base task_id (without _run_X suffix)
                    base_task_id = re.sub(r"_run_\d+$", "", task_id)
                    key = (base_task_id, trial_number)
                    verified_path = verified_paths.get(key)
                    if not verified_path:
                        # Try with original task_id
                        key = (task_id, trial_number)
                        verified_path = verified_paths.get(key)

            download_tasks.append(
                _download_run_data(
                    task_data=task,
                    output_dir=task_dir,
                    api_client=client,
                    verified_file_path=verified_path,
                )
            )

        # Execute downloads concurrently
        results = await asyncio.gather(*download_tasks, return_exceptions=True)

        # Process results
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                errors.append(f"Task {tasks[i].get('task_id')}: {result}")
                logger.warning(f"Download failed: {result}")
            else:
                tasks_downloaded += 1

        logger.info(f"Downloaded {tasks_downloaded} tasks")
        if errors:
            logger.warning(f"Failed to download {len(errors)} tasks")

        return {
            "success": True,
            "tasks_downloaded": tasks_downloaded,
            "errors": errors,
        }

    try:
        async with get_api_client(api_client) as client:
            return await _do_download(client)
    except Exception as e:
        logger.error(f"Failed to download batch outputs: {e}")
        raise


async def download_run_details(
    run_id: str,
    output_path: str,
    api_client: BenchmarkAPIClient | None = None,
    include_trace: bool = True,
) -> dict:
    """
    Download run details (metadata and traces) for all tasks using atomic v1 endpoint.

    Uses concurrent requests to fetch execution details for each task individually.
    For each task folder, saves:
    - metadata.json: Full task execution detail from v1 API (includes trace, verifications, etc.)

    Args:
        run_id: Benchmark run ID
        output_path: Path to existing step folder with task directories
        api_client: Optional API client (will create if not provided)
        include_trace: Include agent trace with message history (default: True)

    Returns:
        {
            "success": True,
            "tasks_processed": 10,
            "tasks_with_trace": 8,
            "errors": []
        }
    """
    output_dir = Path(output_path)

    if not output_dir.exists():
        logger.error(f"Output directory does not exist: {output_dir}")
        raise ValueError(f"Output directory does not exist: {output_dir}")

    logger.info(f"Downloading run details for: {run_id}")
    logger.info(f"Output directory: {output_dir}")
    logger.info(f"Include trace: {include_trace}")

    async def _do_download(client: BenchmarkAPIClient):
        # Get the list of tasks from v1 endpoint
        try:
            run_overview = await client._request(
                method="GET",
                endpoint=f"/v1/benchmark-runs/{run_id}",
            )
        except APIError as e:
            logger.error(f"Failed to get run overview: {e}")
            raise

        task_runs = run_overview.get("task_runs", {})
        if not task_runs:
            logger.warning("No tasks found in run")
            return {
                "success": True,
                "tasks_processed": 0,
                "tasks_with_trace": 0,
                "errors": [],
            }

        task_ids = list(task_runs.keys())
        logger.info(f"Found {len(task_ids)} tasks in run")

        tasks_processed = 0
        tasks_with_trace = 0
        errors = []

        # Create concurrent download tasks
        async def fetch_and_save_task(task_id: str):
            nonlocal tasks_processed, tasks_with_trace

            # Find matching folder by substring match
            task_folder = output_dir

            try:
                # Fetch task execution detail with trace
                task_detail = await client.get_task_execution_detail(
                    benchmark_run_id=run_id,
                    task_id=task_id,
                    include_trace=include_trace,
                    include_verifications=True,
                )

                # Save entire task execution detail as metadata
                metadata_path = task_folder / f"_run_metadata_{task_id}.json"
                with open(metadata_path, "w") as f:
                    json.dump(task_detail, f, indent=2)
                logger.info(f"Saved metadata for: {task_id}")

                # Check if trace data is present
                has_trace = False
                executions = task_detail.get("executions", [])
                for execution in executions:
                    agent_trace = execution.get("agent_trace", {})
                    if isinstance(agent_trace, dict):
                        message_history = agent_trace.get("message_history", [])
                        if message_history:
                            has_trace = True
                            break

                if has_trace:
                    tasks_with_trace += 1
                    logger.debug(f"Task {task_id}: trace data present")
                else:
                    logger.debug(f"Task {task_id}: no trace data")

                tasks_processed += 1
                return None

            except Exception as e:
                error_msg = f"Task {task_id}: {e}"
                errors.append(error_msg)
                logger.warning(f"Failed to process task: {error_msg}")
                return error_msg

        # Execute all downloads concurrently
        logger.info(f"Starting concurrent downloads for {len(task_ids)} tasks")
        await asyncio.gather(*[fetch_and_save_task(task_id) for task_id in task_ids])

        logger.info(f"Processed {tasks_processed} tasks")
        logger.info(f"Tasks with trace data: {tasks_with_trace}")
        if errors:
            logger.warning(f"Failed to process {len(errors)} tasks")

        return {
            "success": True,
            "tasks_processed": tasks_processed,
            "tasks_with_trace": tasks_with_trace,
            "errors": errors,
        }

    try:
        async with get_api_client(api_client) as client:
            return await _do_download(client)
    except Exception as e:
        logger.error(f"Failed to download run details: {e}")
        raise
