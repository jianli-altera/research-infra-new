"""Download benchmark run tasks with validation and retry logic."""

import asyncio
import json
import logging
import os
import shutil
import zipfile
from typing import Dict, Optional

import aiohttp
import requests

# Set up logging
logger = logging.getLogger("download_benchmark_run_tasks")

MODAL_BASE_URL = "https://shortcut-staging--shortcut-runner-benchmark-api.modal.run"

# Retry configuration
MAX_RETRIES = 3
RETRY_DELAY = 1  # seconds
MAX_CONCURRENT_DOWNLOADS = 20  # Maximum concurrent downloads

# Global session variable (set by get_session context manager)
_session: Optional[aiohttp.ClientSession] = None


def get_session() -> aiohttp.ClientSession:
    """Get the global aiohttp session. Must be called within async context."""
    if _session is None:
        raise RuntimeError(
            "Session not initialized. Use session_context() context manager."
        )
    return _session


def validate_excel_file(filepath: str, original_url: str) -> bool:
    """
    Validate that an Excel file is a valid zip archive (which .xlsx files are).

    Args:
        filepath: Path to the Excel file to validate

    Returns:
        True if file is valid, False otherwise
    """
    try:
        # Check if file exists and has content
        if not os.path.exists(filepath):
            logger.warning(f"Excel file {filepath} does not exist")
            return False

        file_size = os.path.getsize(filepath)
        if file_size == 0:
            logger.warning(f"Excel file {filepath} is empty")
            return False

        # Try to open as a zip file (xlsx files are zip archives)
        with zipfile.ZipFile(filepath, "r") as zf:
            # Check for basic Excel structure
            namelist = zf.namelist()

            # Excel files should have at least these components
            has_workbook = any("workbook" in name.lower() for name in namelist)
            has_worksheets = any("worksheet" in name.lower() for name in namelist)

            if not (has_workbook or has_worksheets):
                # Even minimal Excel files should have some expected structure
                # But if it's a valid zip, we'll consider it valid for download purposes
                logger.debug(
                    f"Excel file {filepath} has unusual structure but is a valid zip"
                )

            # If we can read the zip file, it's valid enough for our purposes
            logger.debug(f"Successfully validated Excel file {filepath}")
            return True

    except zipfile.BadZipFile:
        logger.error(f"File {filepath} is not a valid zip/Excel file")
        return False
    except Exception as e:
        logger.error(f"Failed to validate Excel file {original_url}: {e}")
        return False


async def download_file_with_retry(
    url: str,
    filepath: str,
    max_retries: int = MAX_RETRIES,
    validate: bool = True,
) -> bool:
    """
    Download a file with retry logic and optional validation.

    Args:
        url: URL to download from
        filepath: Path where the file should be saved
        max_retries: Maximum number of retry attempts
        validate: Whether to validate the downloaded Excel file

    Returns:
        True if download and validation succeeded, False otherwise
    """
    session = get_session()

    for attempt in range(max_retries):
        try:
            # Download the file
            async with session.get(
                url, timeout=aiohttp.ClientTimeout(total=30)
            ) as response:
                response.raise_for_status()
                content = await response.read()

            # Save the file
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            with open(filepath, "wb") as f:
                f.write(content)

            # Validate if requested
            if validate:
                if not validate_excel_file(filepath, url):
                    logger.error(f"Downloaded file failed validation: {filepath}")
                    raise ValueError(f"Downloaded file failed validation: {filepath}")

            logger.debug(f"Successfully downloaded {filepath}")
            return True

        except Exception as e:
            logger.warning(f"Attempt {attempt + 1}/{max_retries} failed {e}")

            # Clean up failed download
            if os.path.exists(filepath):
                try:
                    os.remove(filepath)
                except Exception:
                    pass

            # Retry after delay if not last attempt
            if attempt < max_retries - 1:
                await asyncio.sleep(RETRY_DELAY)
            else:
                logger.error(f"Failed to download {url} after {max_retries} attempts")
                return False

    return False


async def download_longcut_single_task(
    task_id: str,
    run: Dict,
    task_definition: Dict,
    run_dir: str,
    task_repo_path: str,
    benchmark_id: str,
) -> Optional[Dict]:
    """
    Download output file for a longcut run and return paths to all required files.

    Args:
        task_id: Base task ID
        run: Run data from the longcut task group
        task_definition: Task definition with file paths
        run_dir: Directory where the task output should be saved
        task_repo_path: Path to task repository with initial and reference files
        benchmark_id: Longcut benchmark ID

    Returns:
        Dictionary with file paths if successful, None otherwise
    """
    run_id = run["run_id"]
    task_dir = os.path.join(run_dir, task_id, run_id)

    try:
        os.makedirs(task_dir, exist_ok=True)

        # Download output file (skip if already exists)
        output_path = os.path.join(task_dir, "output.xlsx")
        if os.path.exists(output_path):
            logger.debug(f"Output file already exists for {run_id}, skipping download")
        else:
            # Longcut uses full GCS path format
            output_file_path = run["output_file"]
            # Remove leading slash if present
            if output_file_path.startswith("/"):
                output_file_path = output_file_path[1:]
            output_url = f"{MODAL_BASE_URL}/files/{output_file_path}"
            if not await download_file_with_retry(output_url, output_path):
                shutil.rmtree(task_dir, ignore_errors=True)
                return None
            logger.debug(f"Downloaded output file to {output_path}")
        result = {"output_file": output_path}

        # Check task repo first, download if not found
        files_needed = [
            ("reference_file", "golden.xlsx"),
            ("initial_file", "initial.xlsx"),
        ]
        for task_def_key, filename in files_needed:
            # Check if file exists in task repo
            repo_path = os.path.join(task_repo_path, task_id, filename)
            if os.path.exists(repo_path):
                result[task_def_key] = repo_path
                logger.debug(f"Using {filename} from task repo for {task_id}")
            else:
                # File not in repo, download to repo
                task_path = os.path.dirname(repo_path)
                os.makedirs(task_path, exist_ok=True)

                # Save user_query as text file
                user_query_path = os.path.join(task_path, "user_query.txt")
                if "user_query" in task_definition:
                    with open(user_query_path, "w", encoding="utf-8") as f:
                        f.write(task_definition["user_query"])

                url = (
                    f"{MODAL_BASE_URL}/files/benchmarks/{task_definition[task_def_key]}"
                )
                if not await download_file_with_retry(url, repo_path):
                    shutil.rmtree(task_dir, ignore_errors=True)
                    return None
                result[task_def_key] = repo_path
                logger.debug(f"Downloaded {filename} to task repo for {task_id}")

        logger.info(f"Successfully prepared all files for run {run_id}")
        return result

    except Exception as e:
        logger.error(f"Error downloading run {run_id}: {e}")
        shutil.rmtree(task_dir, ignore_errors=True)
        return None


async def download_single_task(
    task: Dict,
    task_definition: Dict,
    run_dir: str,
    task_repo_path: str,
) -> Optional[Dict]:
    """
    Download output file and return paths to all required files.

    Args:
        task: Task data from the run
        task_definition: Task definition with file paths
        run_dir: Directory where the task output should be saved
        task_repo_path: Path to task repository with initial and reference files

    Returns:
        Dictionary with file paths if successful, None otherwise
    """
    task_id = task["task_id"]
    task_dir = os.path.join(run_dir, task_id)
    base_task_id = task_id.split("_run")[0]

    try:
        os.makedirs(task_dir, exist_ok=True)

        # Download output file (skip if already exists)
        output_path = os.path.join(task_dir, "output.xlsx")
        if os.path.exists(output_path):
            logger.debug(f"Output file already exists for {task_id}, skipping download")
        else:
            output_url = f"{MODAL_BASE_URL}/files/{task['output_file']}"
            if not await download_file_with_retry(output_url, output_path):
                shutil.rmtree(task_dir, ignore_errors=True)
                return None
            logger.debug(f"Downloaded output file to {output_path}")
        result = {"output_file": output_path}

        # Check task repo first, download if not found
        files_needed = [
            ("reference_file", "golden.xlsx"),
            ("initial_file", "initial.xlsx"),
        ]
        for task_def_key, filename in files_needed:
            # Check if file exists in task repo
            repo_path = os.path.join(task_repo_path, base_task_id, filename)
            if os.path.exists(repo_path):
                result[task_def_key] = repo_path
                logger.debug(f"Using {filename} from task repo for {task_id}")
            else:
                # File not in repo, download to repo
                task_path = os.path.dirname(repo_path)
                os.makedirs(task_path, exist_ok=True)

                # Save user_query as text file
                user_query_path = os.path.join(task_path, "user_query.txt")
                if "user_query" in task_definition:
                    with open(user_query_path, "w", encoding="utf-8") as f:
                        f.write(task_definition["user_query"])

                url = (
                    f"{MODAL_BASE_URL}/files/benchmarks/{task_definition[task_def_key]}"
                )
                if not await download_file_with_retry(url, repo_path):
                    shutil.rmtree(task_dir, ignore_errors=True)
                    return None
                result[task_def_key] = repo_path
                logger.debug(f"Downloaded {filename} to task repo for {task_id}")

        logger.info(f"Successfully prepared all files for task {task_id}")
        return result

    except Exception as e:
        logger.error(f"Error downloading task {task_id}: {e}")
        shutil.rmtree(task_dir, ignore_errors=True)
        return None


async def download_longcut_tasks(
    benchmark_id: str,
    task_repo_path: str,
    output_dir: str = ".",
    quiet: bool = False,
    single_task_id: str = None,
) -> Dict:
    """
    Download all tasks for a longcut benchmark run from the Modal API concurrently.

    Args:
        benchmark_id: ID of the longcut benchmark run to download
        task_repo_path: Path to task repository for storing/retrieving initial and reference files
        output_dir: Base directory for storing downloaded run files (default: current directory)
        quiet: Whether to suppress logging output
        single_task_id: If provided, only download and process this specific task ID

    Returns:
        Dictionary with download statistics, failed tasks, and task file paths
    """
    if quiet:
        logger.setLevel(logging.CRITICAL)
    else:
        logger.setLevel(logging.INFO)

    run_dir = os.path.join(output_dir, benchmark_id)
    stats = {
        "total_tasks": 0,
        "successful_downloads": 0,
        "failed_downloads": [],
        "run_dir": run_dir,
        "task_files": {},
    }

    logger.info(f"Processing longcut run {benchmark_id}")
    os.makedirs(run_dir, exist_ok=True)

    try:
        # Get test definitions (using synchronous requests for metadata)
        tests_response = requests.get(f"{MODAL_BASE_URL}/tests", timeout=30)
        tests_response.raise_for_status()
        test_definitions_map = {test["task_id"]: test for test in tests_response.json()}

        # Get longcut benchmark details
        url = f"{MODAL_BASE_URL}/runs/{benchmark_id}/longcut-details"
        run_response = requests.get(url, timeout=30)
        run_response.raise_for_status()
        response_data = run_response.json()

        task_groups = response_data.get("task_groups", [])

        # Flatten task_groups into individual runs
        all_runs = []
        for task_group in task_groups:
            task_id = task_group["task_id"]

            # Filter to single task if specified
            if single_task_id and task_id != single_task_id:
                continue

            for run in task_group.get("runs", []):
                all_runs.append({"task_id": task_id, "run": run})

        stats["total_tasks"] = len(all_runs)
        logger.info(f"Found {len(all_runs)} runs across {len(task_groups)} task groups")

        # Create semaphore to limit concurrent downloads
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)

        async def download_with_semaphore(task_id, run, task_definition):
            """Download a single run with semaphore to limit concurrency."""
            async with semaphore:
                run_id = run["run_id"]
                logger.info(f"Downloading run: {run_id} for task {task_id}")
                return run_id, await download_longcut_single_task(
                    task_id, run, task_definition, run_dir, task_repo_path, benchmark_id
                )

        # Download all runs concurrently
        global _session
        async with aiohttp.ClientSession() as session:
            _session = session

            download_tasks = []
            for item in all_runs:
                task_id = item["task_id"]
                run = item["run"]

                # Get task definition
                task_definition = test_definitions_map.get(task_id)
                if not task_definition:
                    logger.error(f"No task definition found for {task_id}")
                    stats["failed_downloads"].append(run["run_id"])
                    continue

                # Create download task
                download_tasks.append(
                    download_with_semaphore(task_id, run, task_definition)
                )

            # Wait for all downloads to complete
            results = await asyncio.gather(*download_tasks, return_exceptions=True)

            _session = None

            # Process results
            for result in results:
                if isinstance(result, Exception):
                    logger.error(f"Task failed with exception: {result}")
                    continue

                run_id, task_file_paths = result
                if task_file_paths:
                    stats["successful_downloads"] += 1
                    stats["task_files"][run_id] = task_file_paths
                else:
                    stats["failed_downloads"].append(run_id)

    except requests.RequestException as e:
        logger.error(f"Failed to fetch run data from API: {e}")
    except Exception as e:
        logger.error(f"Unexpected error during download: {e}")

    # Save stats to JSON file
    stats_file = os.path.join(run_dir, "_DOWNLOAD_STATS.json")
    with open(stats_file, "w") as f:
        json.dump(stats, f, indent=2)

    logger.info(
        f"Download complete: {stats['successful_downloads']}/{stats['total_tasks']} successful"
    )
    if stats["failed_downloads"]:
        logger.warning(f"Failed downloads: {', '.join(stats['failed_downloads'])}")

    return stats


async def download_benchmark_run_tasks(
    run_id: str,
    task_repo_path: str,
    output_dir: str = ".",
    quiet: bool = False,
    single_task_id: str = None,
) -> Dict:
    """
    Download all tasks for a benchmark run from the Modal API concurrently.

    Automatically detects run type (shortcut vs longcut) and dispatches to appropriate handler.

    Args:
        run_id: ID of the benchmark run to download
        task_repo_path: Path to task repository for storing/retrieving initial and reference files
        output_dir: Base directory for storing downloaded run files (default: current directory)
        quiet: Whether to suppress logging output
        single_task_id: If provided, only download and process this specific task ID

    Returns:
        Dictionary with download statistics, failed tasks, and task file paths
    """
    # Detect run type and dispatch to appropriate handler
    if "longcut" in run_id:
        return await download_longcut_tasks(
            run_id, task_repo_path, output_dir, quiet, single_task_id
        )

    # Regular shortcut run handling
    if quiet:
        logger.setLevel(logging.CRITICAL)
    else:
        logger.setLevel(logging.INFO)

    run_dir = os.path.join(output_dir, run_id)
    stats = {
        "total_tasks": 0,
        "successful_downloads": 0,
        "failed_downloads": [],
        "run_dir": run_dir,
        "task_files": {},
    }

    logger.info(f"Processing run {run_id}")
    os.makedirs(run_dir, exist_ok=True)

    try:
        # Get test definitions (using synchronous requests for metadata)
        tests_response = requests.get(f"{MODAL_BASE_URL}/tests", timeout=30)
        tests_response.raise_for_status()
        test_definitions_map = {test["task_id"]: test for test in tests_response.json()}

        # Get all tasks from the run
        run_response = requests.get(f"{MODAL_BASE_URL}/runs/{run_id}", timeout=30)
        run_response.raise_for_status()
        tasks = run_response.json().get("tasks", [])

        # Filter to single task if specified
        if single_task_id:
            tasks = [t for t in tasks if t["task_id"] == single_task_id]
            if not tasks:
                logger.error(f"Task {single_task_id} not found in run {run_id}")
                return stats
            logger.info(f"Processing single task: {single_task_id}")

        stats["total_tasks"] = len(tasks)
        logger.info(f"Found {len(tasks)} tasks")

        # Create semaphore to limit concurrent downloads
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)

        async def download_with_semaphore(task, task_definition):
            """Download a single task with semaphore to limit concurrency."""
            async with semaphore:
                task_id = task["task_id"]
                logger.info(f"Downloading task: {task_id}")
                return task_id, await download_single_task(
                    task, task_definition, run_dir, task_repo_path
                )

        # Download all tasks concurrently
        global _session
        async with aiohttp.ClientSession() as session:
            _session = session

            download_tasks = []
            for task in tasks:
                task_id = task["task_id"]
                base_task_id = task_id.split("_run")[0]

                # Get task definition
                task_definition = test_definitions_map.get(base_task_id)
                if not task_definition:
                    logger.error(f"No task definition found for {base_task_id}")
                    stats["failed_downloads"].append(task_id)
                    continue

                # Create download task
                download_tasks.append(download_with_semaphore(task, task_definition))

            # Wait for all downloads to complete
            results = await asyncio.gather(*download_tasks, return_exceptions=True)

            _session = None

            # Process results
            for result in results:
                if isinstance(result, Exception):
                    logger.error(f"Task failed with exception: {result}")
                    continue

                task_id, task_file_paths = result
                if task_file_paths:
                    stats["successful_downloads"] += 1
                    stats["task_files"][task_id] = task_file_paths
                else:
                    stats["failed_downloads"].append(task_id)

    except requests.RequestException as e:
        logger.error(f"Failed to fetch run data from API: {e}")
    except Exception as e:
        logger.error(f"Unexpected error during download: {e}")

    # Save stats to JSON file
    stats_file = os.path.join(run_dir, "_DOWNLOAD_STATS.json")
    with open(stats_file, "w") as f:
        json.dump(stats, f, indent=2)

    logger.info(
        f"Download complete: {stats['successful_downloads']}/{stats['total_tasks']} successful"
    )
    if stats["failed_downloads"]:
        logger.warning(f"Failed downloads: {', '.join(stats['failed_downloads'])}")

    return stats
