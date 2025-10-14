import logging
import os
import uuid
from pathlib import Path

from benchmarking.service.agents.diff_agent import (
    DiffConfig,
    run_diff_comparison,
)
from benchmarking.service.database import BenchmarkDatabase


async def run_golden_diff_for_task(
    task_id: str, url: str, cookie: str, vercel_bypass_header: str | None
) -> dict:
    """Run golden diff and update database."""
    db = BenchmarkDatabase()

    os.makedirs("/data/diffs", exist_ok=True)
    task_uuid = str(uuid.uuid4())
    diff_dir = f"/data/diffs/{task_uuid}"
    os.makedirs(diff_dir, exist_ok=True)

    print(f"Task {task_id} -> UUID: {task_uuid}")

    test_case = await db.get_test_case(task_id)
    if not test_case:
        return {
            "task_id": task_id,
            "success": False,
            "golden_diff": None,
            "error": f"Test case '{task_id}' not found in database",
        }

    initial_file = test_case.get("initial_file")
    reference_file = test_case.get("reference_file")

    if not initial_file or not reference_file:
        return {
            "task_id": task_id,
            "success": False,
            "golden_diff": None,
            "error": "Missing initial_file or reference_file",
        }

    initial_path = f"/data/benchmarks{initial_file}"
    golden_path = f"/data/benchmarks{reference_file}"

    if not Path(initial_path).exists():
        return {
            "task_id": task_id,
            "success": False,
            "golden_diff": None,
            "error": f"Initial file not found: {initial_path}",
        }

    if not Path(golden_path).exists():
        return {
            "task_id": task_id,
            "success": False,
            "golden_diff": None,
            "error": f"Reference file not found: {golden_path}",
        }

    try:
        print(f"Running AI analysis query for task '{task_id}'")

        config = DiffConfig(
            url=url,
            session_cookie=cookie,
            vercel_bypass_header=vercel_bypass_header,
            video_dir=diff_dir,
            primary_file=golden_path,
            supplementary_file=initial_path,
            output_dir=f"/tmp/golden_diff_output_{task_id}",
            task_name="golden_diff_analysis",
        )

        golden_diff, share_link = await run_diff_comparison(config)

        logging.info(
            f"Extracted golden diff for task '{task_id}' (UUID: {task_uuid}): {len(golden_diff)} characters"
        )

        print(f"Golden diff for task '{task_id}': {golden_diff}")

        success = await db.update_test_case(task_id, {"golden_diff": golden_diff})

        if success:
            logging.info(
                f"Successfully updated golden diff for task '{task_id}': {golden_diff[:200]}..."
            )
            return {"task_id": task_id, "success": True, "golden_diff": golden_diff}
        else:
            return {
                "task_id": task_id,
                "success": False,
                "golden_diff": golden_diff,
                "error": "Failed to update database",
            }

    except Exception as e:
        print(f"Error processing golden diff for task '{task_id}': {e}")
        import traceback

        return {
            "task_id": task_id,
            "success": False,
            "golden_diff": None,
            "error": str(e),
            "traceback": traceback.format_exc(),
        }
