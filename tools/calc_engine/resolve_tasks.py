"""
given a tag and # of tasks to sample
get all task_ids
download all goldens
load goldens into shortcut sdk (headless)
execute workbook.calculate()
download the result
modify the task to use the result as the new golden
run in parallel

Usage:
    uv run -m tools.calc_engine.resolve_tasks --tag "unit_test" --num_tasks 1 --num_workers 1
"""

import argparse
import io
import logging
import os
import random
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from shortcut_sdk import WorkbookClientConfig

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


TASK_API_URL = (
    "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
)

# Headless server configuration
HEADLESS_SERVER_URL = os.environ.get(
    "HEADLESS_SERVER_URL",
    "https://fairies-dev--spreadsheet-session-api-session-api.modal.run/",
)


def get_tasks_by_tag(
    tag: str | list[str], page_size: int = 100, tag_operator: str = "AND"
) -> list[dict]:
    """Fetch all tasks with the given tag(s).

    Args:
        tag: Single tag string or list of tags to filter by
        page_size: Number of results per page (max 100)
        tag_operator: "AND" (default) or "OR" - logic for multiple tags
    """
    all_tasks = []
    page = 1

    # Ensure tags is a list for consistent handling
    tags = [tag] if isinstance(tag, str) else tag

    while True:
        url = f"{TASK_API_URL}/v1/tasks"
        # requests library automatically formats list values as repeated params
        # e.g., {"tags": ["tag1", "tag2"]} becomes ?tags=tag1&tags=tag2
        params = {
            "tags": tags,
            "page": page,
            "page_size": page_size,
            "tag_operator": tag_operator,
        }

        logger.debug(
            f"Fetching tasks page {page} (tags={tags}, operator={tag_operator})..."
        )
        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()

        data = response.json()
        tasks = data.get("tasks", [])
        all_tasks.extend(tasks)

        if not data.get("has_more", False):
            break

        page += 1

    tag_str = ", ".join(tags)
    logger.info(
        f"Found {len(all_tasks)} tasks with tag(s) '{tag_str}' (operator={tag_operator})"
    )
    return all_tasks


def get_task_detail(task_id: str) -> dict:
    """Get detailed information about a task including golden file."""
    url = f"{TASK_API_URL}/v1/tasks/{task_id}"
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.json()


def download_file(file_url: str) -> bytes:
    """Download a file from URL and return bytes."""
    response = requests.get(file_url, timeout=60)
    response.raise_for_status()
    return response.content


def update_task_golden(task_id: str, golden_file_bytes: bytes, filename: str) -> dict:
    """Update a task with a new golden file."""
    url = f"{TASK_API_URL}/update-test/{task_id}"

    files = {
        "golden_file": (
            filename,
            io.BytesIO(golden_file_bytes),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    }

    response = requests.put(url, files=files, timeout=60)
    response.raise_for_status()
    return response.json()


def resolve_task(task_id: str, client_config: WorkbookClientConfig) -> dict:
    """
    Process a single task:
    1. Download reference data file (golden)
    2. Load into shortcut_sdk
    3. Execute workbook.calculate()
    4. Download result
    5. Update task with new golden
    """
    logger.debug(f"[{task_id}] Starting resolution...")

    try:
        # Get task details
        task = get_task_detail(task_id)
        reference_data_files = task.get("reference_data_files", [])

        if not reference_data_files:
            logger.warning(f"[{task_id}] No reference data files found, skipping")
            return {
                "task_id": task_id,
                "status": "skipped",
                "reason": "no_reference_data",
            }

        # Use the first reference data file as the golden
        golden_path = reference_data_files[0]
        golden_filename = golden_path.split("/")[-1]  # Extract filename from path

        # Construct the file download URL with /benchmarks prefix
        golden_url = f"{TASK_API_URL}/files/benchmarks{golden_path}"

        logger.debug(f"[{task_id}] Downloading golden file from {golden_url}")
        golden_content = download_file(golden_url)

        # Create temporary files for processing
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as temp_golden:
            temp_golden.write(golden_content)
            temp_golden_path = temp_golden.name

        try:
            # Create client and process file
            with client_config.create_client() as client:
                logger.debug(f"[{task_id}] Session created: {client.session_id}")

                # Upload golden file
                logger.debug(f"[{task_id}] Uploading golden file")
                client.upload_file(temp_golden_path)

                # Execute workbook.calculate() with proper state restoration
                logger.debug(f"[{task_id}] Executing workbook.calculate()")
                client.execute("""
        async function execute(): Promise<void> {
  const restoreWorkbookState = () => {
          workbook.originalWorkbook.resumeCalcService(shouldRecalcAllFormulas);
          workbook.originalWorkbook.calculate(CalculationType.minimal);
          workbook.originalWorkbook.resumeEvent();
          workbook.originalWorkbook.resumePaint();
          workbook.originalWorkbook.repaint();
          workbook.originalWorkbook.options.calculationMode = GC.Spread.Sheets.CalculationMode.auto;
          restoreConsole();
        };
    restoreWorkbookState();
    workbook.calculate();
    }
        """)

                # Download result
                with tempfile.NamedTemporaryFile(
                    suffix=".xlsx", delete=False
                ) as temp_result:
                    result_path = temp_result.name

                logger.debug(f"[{task_id}] Downloading calculated result")
                client.download_file(result_path)

                # Read result file
                with open(result_path, "rb") as f:
                    result_content = f.read()

                # Clean up result temp file
                os.unlink(result_path)

            # Update task with new golden
            logger.debug(f"[{task_id}] Updating task with new golden")
            update_result = update_task_golden(task_id, result_content, golden_filename)

            logger.info(f"[{task_id}] Successfully resolved!")
            return {
                "task_id": task_id,
                "status": "success",
                "update_result": update_result,
            }

        finally:
            # Clean up golden temp file
            if os.path.exists(temp_golden_path):
                os.unlink(temp_golden_path)

    except Exception as e:
        logger.error(f"[{task_id}] Error: {str(e)}")
        return {"task_id": task_id, "status": "error", "error": str(e)}


def main():
    parser = argparse.ArgumentParser(
        description="Resolve tasks by recalculating golden files"
    )
    parser.add_argument(
        "--tag",
        type=str,
        action="append",
        required=True,
        help="Tag to filter tasks (can be specified multiple times for multiple tags)",
    )
    parser.add_argument(
        "--num_tasks", type=int, required=True, help="Number of tasks to sample"
    )
    parser.add_argument(
        "--num_workers", type=int, required=True, help="Number of parallel workers"
    )
    parser.add_argument(
        "--tag-operator",
        type=str,
        choices=["AND", "OR"],
        default="AND",
        help="Operator for multiple tags: AND (all tags required) or OR (any tag matches)",
    )
    parser.add_argument(
        "--headless-server",
        type=str,
        default=HEADLESS_SERVER_URL,
        help="Headless server URL (default: http://localhost:3000/api or HEADLESS_SERVER_URL env var)",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level (default: INFO). Use DEBUG for detailed per-task operations.",
    )
    args = parser.parse_args()

    # Set log level based on argument
    logger.setLevel(args.log_level)
    # Also update the root logger to respect the level
    logging.getLogger().setLevel(args.log_level)

    tags = args.tag if len(args.tag) > 1 else args.tag[0]
    num_tasks = args.num_tasks
    num_workers = args.num_workers
    tag_operator = args.tag_operator

    logger.info("Configuration:")
    logger.info(f"  Tag(s): {args.tag}")
    logger.info(f"  Tag operator: {tag_operator}")
    logger.info(f"  Number of tasks: {num_tasks}")
    logger.info(f"  Workers: {num_workers}")
    logger.info(f"  Headless server: {args.headless_server}")

    # Fetch tasks
    all_tasks = get_tasks_by_tag(tags, tag_operator=tag_operator)

    if len(all_tasks) == 0:
        logger.warning("No tasks found with the given tag")
        return

    # Sample tasks
    if num_tasks > len(all_tasks):
        logger.warning(
            f"Requested {num_tasks} tasks but only {len(all_tasks)} available"
        )
        num_tasks = len(all_tasks)

    sampled_tasks = random.sample(all_tasks, num_tasks)
    task_ids = [task["task_id"] for task in sampled_tasks]

    logger.info(f"Sampled {len(task_ids)} tasks")
    logger.debug(f"Task IDs: {task_ids}")

    # Create client config
    client_config = WorkbookClientConfig(
        base_url=args.headless_server, spreadsheet_type="spreadjs"
    )

    # Process tasks in parallel
    results = []
    with ThreadPoolExecutor(max_workers=num_workers) as executor:
        future_to_task = {
            executor.submit(resolve_task, task_id, client_config): task_id
            for task_id in task_ids
        }

        for future in as_completed(future_to_task):
            task_id = future_to_task[future]
            try:
                result = future.result()
                results.append(result)
            except Exception as e:
                logger.error(f"[{task_id}] Unexpected error: {str(e)}")
                results.append({"task_id": task_id, "status": "error", "error": str(e)})

    # Print summary
    logger.info("=" * 60)
    logger.info("SUMMARY")
    logger.info("=" * 60)

    success_count = sum(1 for r in results if r["status"] == "success")
    error_count = sum(1 for r in results if r["status"] == "error")
    skipped_count = sum(1 for r in results if r["status"] == "skipped")

    logger.info(f"Total: {len(results)}")
    logger.info(f"Success: {success_count}")
    logger.info(f"Errors: {error_count}")
    logger.info(f"Skipped: {skipped_count}")

    if error_count > 0:
        logger.error("Failed tasks:")
        for result in results:
            if result["status"] == "error":
                logger.error(
                    f"  - {result['task_id']}: {result.get('error', 'Unknown error')}"
                )


if __name__ == "__main__":
    main()
