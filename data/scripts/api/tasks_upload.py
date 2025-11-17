#!/usr/bin/env python3
"""
Upload all programmatically verifiable tasks to benchmark API.

Reads tasks from local directory and creates them via API.
"""

import argparse
import asyncio
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.utils.logger import setup_logger

logger = setup_logger("upload_tasks")

API_BASE = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"


def read_task_data(task_dir: Path, tag_override: str | None = None) -> dict | None:
    """
    Read task data from directory.

    Returns:
        Task data dict or None if required files missing
    """
    task_id = task_dir.name

    # Find init and golden files - assert only one of each exists
    init_files = list(task_dir.glob("*init*.xlsx"))
    golden_files = list(task_dir.glob("*golden*.xlsx"))

    if len(init_files) == 0:
        logger.warning(f"{task_id}: No init file found")
        return None
    if len(init_files) > 1:
        logger.warning(f"{task_id}: Multiple init files found: {[f.name for f in init_files]}")
        return None

    if len(golden_files) == 0:
        logger.warning(f"{task_id}: No golden file found")
        return None
    if len(golden_files) > 1:
        logger.warning(f"{task_id}: Multiple golden files found: {[f.name for f in golden_files]}")
        return None

    init_file = init_files[0]
    golden_file = golden_files[0]
    prompt_file = task_dir / "prompt.txt"
    tags_file = task_dir / "tags.txt"

    # Check if prompt exists
    if not prompt_file.exists():
        logger.warning(f"{task_id}: Missing prompt.txt")
        return None

    # Tags can be overridden or read from file
    if tag_override:
        tags = [tag_override]
    else:
        if not tags_file.exists():
            logger.warning(f"{task_id}: Missing tags.txt")
            return None

    # Read file contents
    try:
        initial_file_bytes = init_file.read_bytes()
        golden_file_bytes = golden_file.read_bytes()
        user_query = prompt_file.read_text().strip()

        # Parse tags (comma-separated) if not overridden
        if not tag_override:
            tags_text = tags_file.read_text().strip()
            tags = [tag.strip() for tag in tags_text.split(",") if tag.strip()]

        # Find supplementary files (PDFs and Excel files)
        # Exclude init files, golden files, output_colored files, and temp files
        supplementary_files = []

        # Add PDFs
        for pdf_file in task_dir.glob("*.pdf"):
            supplementary_files.append((pdf_file.name, pdf_file.read_bytes()))

        # Add Excel files (exclude init/golden files, output_colored, and temp files)
        for xlsx_file in task_dir.glob("*.xlsx"):
            # Skip files containing "init" or "golden", output_colored, or temp files
            if (
                "init" not in xlsx_file.name.lower()
                and "golden" not in xlsx_file.name.lower()
                and not xlsx_file.name.startswith("output_colored")
                and not xlsx_file.name.startswith("~$")
            ):
                supplementary_files.append((xlsx_file.name, xlsx_file.read_bytes()))

        return {
            "task_id": task_id,
            "initial_file": initial_file_bytes,
            "initial_filename": init_file.name,
            "user_query": user_query,
            "golden_file": golden_file_bytes,
            "golden_filename": golden_file.name,
            "supplementary_files": supplementary_files if supplementary_files else None,
            "tags": tags,
        }

    except Exception as e:
        logger.error(f"{task_id}: Error reading files: {e}")
        return None


async def upload_tasks(tasks_dir: Path, dry_run: bool = True, tag_override: str | None = None):
    """
    Upload all tasks to benchmark API.

    Args:
        tasks_dir: Directory containing task folders
        dry_run: If True, don't actually upload (just validate)
        tag_override: If provided, use this tag instead of tags.txt
    """
    # Find all task directories
    task_dirs = [d for d in tasks_dir.iterdir() if d.is_dir()]
    logger.info(f"Found {len(task_dirs)} task directories")

    if tag_override:
        logger.info(f"Using tag override: {tag_override}")

    # Read task data
    logger.info("Reading task data...")
    tasks_to_upload = []
    skipped = []

    for task_dir in sorted(task_dirs):
        task_data = read_task_data(task_dir, tag_override=tag_override)
        if task_data:
            tasks_to_upload.append(task_data)
        else:
            skipped.append(task_dir.name)

    logger.info(f"Valid tasks: {len(tasks_to_upload)}")
    logger.info(f"Skipped tasks: {len(skipped)}")

    if skipped:
        logger.info(f"Skipped: {', '.join(skipped)}")

    # Show summary
    tasks_with_attachments = sum(1 for t in tasks_to_upload if t.get("supplementary_files"))
    logger.info(f"Tasks with attachments: {tasks_with_attachments}")

    if dry_run:
        logger.info("\n" + "=" * 80)
        logger.info("DRY RUN - No tasks will be uploaded")
        logger.info("=" * 80)
        logger.info("\nSample tasks to upload:")
        for task_data in tasks_to_upload[:5]:
            logger.info(f"\n{task_data['task_id']}:")
            logger.info(f"  Query length: {len(task_data['user_query'])} chars")
            logger.info(f"  Tags: {', '.join(task_data['tags'])}")
            if task_data.get("supplementary_files"):
                attachment_names = [name for name, _ in task_data["supplementary_files"]]
                logger.info(f"  Attachments: {', '.join(attachment_names)}")
        logger.info("\n" + "=" * 80)
        logger.info(f"Total: {len(tasks_to_upload)} tasks ready to upload")
        logger.info("=" * 80)
        logger.info("\nTo upload, run with --execute flag")
        return

    # Upload tasks
    logger.info("\n" + "=" * 80)
    logger.info("UPLOADING TASKS")
    logger.info("=" * 80)

    async with BenchmarkAPIClient(base_url=API_BASE, max_concurrent=10) as client:
        # await client.delete_tasks_batch([task_data["task_id"] for task_data in tasks_to_upload])
        result = await client.create_tasks_batch(tasks_to_upload)

        logger.info("\n" + "=" * 80)
        logger.info("UPLOAD COMPLETE")
        logger.info("=" * 80)
        logger.info(f"Created: {result['created']}")
        logger.info(f"Failed: {result['failed']}")

        if result["errors"]:
            logger.info("\nErrors:")
            for task_id, error in result["errors"][:10]:  # Show first 10 errors
                logger.error(f"  {task_id}: {error}")

            if len(result["errors"]) > 10:
                logger.info(f"  ... and {len(result['errors']) - 10} more errors")

        logger.info("\n" + "=" * 80)


async def main():
    """
    Main entry point.

    Example:
    uv run -m data.scripts.api.tasks_upload --dir local_data/pv_v2_1 --tag pv_release_v21 --execute
    """
    parser = argparse.ArgumentParser(
        description="Upload tasks to benchmark API",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path("data/sources/pv_v2_1"),
        help="Directory containing task folders",
    )
    parser.add_argument(
        "--tag",
        type=str,
        help="Tag to use for all tasks (overrides tags.txt files)",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Execute upload (default is dry run)",
    )

    args = parser.parse_args()

    tasks_dir = args.dir

    if not tasks_dir.exists():
        logger.error(f"Tasks directory not found: {tasks_dir}")
        return

    dry_run = not args.execute

    await upload_tasks(tasks_dir, dry_run=dry_run, tag_override=args.tag)


if __name__ == "__main__":
    asyncio.run(main())
