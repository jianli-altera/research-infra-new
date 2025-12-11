"""Utilities for release verification - standalone implementations."""

import asyncio
import csv
import io
import json
import re
import time
import warnings
import zipfile
from pathlib import Path

from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL, get_benchmark_api_key
from data.src.core.download import download_batch_outputs, download_run_details
from data.src.core.utils.logger import setup_logger
from data.src.core.verification.verifier_accuracy import verify_accuracy
from data.src.core.verification.verifier_hardcodes import verify as verify_hardcodes
from data.src.core.verification.verifier_overwriting import verify as verify_overwriting
from data.src.core.verification.verifier_placement import verify as verify_placement

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

logger = setup_logger(__name__)


# ============================================================================
# Download Functions
# ============================================================================


async def download_run_outputs(run_id: str, output_dir: str) -> None:
    """Download all batch outputs for a benchmark run.

    Args:
        run_id: Benchmark run ID (e.g., 'benchmark_20251030_020058_6e2abf5d')
        output_dir: Directory to save outputs (will be created if doesn't exist)
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    logger.info(f"Downloading outputs for run: {run_id}")
    logger.info(f"Output directory: {output_path}")
    async with BenchmarkAPIClient(
        base_url=BENCHMARK_API_URL, auth_token=get_benchmark_api_key()
    ) as client:
        await download_batch_outputs(run_id=run_id, output_path=str(output_path), api_client=client)

    logger.info(f"Download complete. Outputs saved to: {output_path}")


async def fetch_tasks_by_tags(
    client: BenchmarkAPIClient,
    tags: list[str],
    require_all_tags: bool = False,
) -> list[dict]:
    """Fetch all tasks matching the specified tags.

    Args:
        client: API client
        tags: List of tags to filter by
        require_all_tags: If True, require ALL tags (AND). If False, require ANY tag (OR).

    Returns:
        List of task dicts
    """
    all_tasks = []
    page = 1
    page_size = 500

    while True:
        logger.info(f"Fetching page {page}...")
        result = await client.get_tasks(
            filter_tags=tags,
            page=page,
            page_size=page_size,
            require_all_tags=require_all_tags,
        )

        tasks = result.get("tests", [])
        if not tasks:
            break

        all_tasks.extend(tasks)
        logger.info(f"  Found {len(tasks)} matching tasks on page {page}")

        if len(tasks) < page_size:
            break

        page += 1

    logger.info(f"Total tasks found: {len(all_tasks)}")
    return all_tasks


async def download_task(
    client: BenchmarkAPIClient,
    task_id: str,
    output_dir: Path,
) -> bool:
    """Download a single task as ZIP and extract to output directory.

    Args:
        client: API client
        task_id: Task ID to download
        output_dir: Directory to extract task files

    Returns:
        True if successful, False otherwise
    """
    try:
        zip_content = await client.export_task(task_id)

        with zipfile.ZipFile(io.BytesIO(zip_content)) as zf:
            zf.extractall(output_dir)

        logger.debug(f"✓ Downloaded {task_id}")
        return True

    except Exception as e:
        logger.error(f"✗ Failed to download {task_id}: {e}")
        return False


async def download_tasks_by_tags(
    tags: list[str],
    output_dir: Path,
    require_all_tags: bool = False,
) -> None:
    """Download tasks matching specified tags.

    Args:
        tags: List of tags to filter by
        output_dir: Directory to save tasks
        require_all_tags: If True, require ALL tags. If False, require ANY tag.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Downloading tasks with tags: {', '.join(tags)}")
    logger.info(f"Tag matching mode: {'ALL tags (AND)' if require_all_tags else 'ANY tag (OR)'}")
    logger.info(f"Output directory: {output_dir}\n")

    async with BenchmarkAPIClient(
        base_url=BENCHMARK_API_URL,
        max_concurrent=10,
        timeout=300,
    ) as client:
        tasks = await fetch_tasks_by_tags(client, tags, require_all_tags)

        if not tasks:
            logger.warning("No tasks found matching the specified tags")
            return

        task_ids = [task["task_id"] for task in tasks]

        logger.info(f"Downloading {len(task_ids)} tasks...\n")

        semaphore = asyncio.Semaphore(10)

        async def download_with_semaphore(task_id: str):
            async with semaphore:
                return await download_task(client, task_id, output_dir)

        results = await asyncio.gather(*[download_with_semaphore(tid) for tid in task_ids])

        success_count = sum(results)
        logger.info("=" * 60)
        logger.info("Download complete!")
        logger.info(f"  Success: {success_count}/{len(task_ids)}")
        logger.info(f"  Output: {output_dir.absolute()}")
        logger.info("=" * 60)


# ============================================================================
# Verification Functions
# ============================================================================

VERIFIERS = {
    "accuracy": verify_accuracy,
    "hardcodes": verify_hardcodes,
    "overwriting": verify_overwriting,
    "placement": verify_placement,
}


def normalize_name(name: str) -> str:
    """Normalize task name by removing spaces and special chars for comparison."""
    return name.replace(" ", "").replace("_", "").lower()


def find_file(path: Path, pattern: str) -> Path | None:
    """Find first non-ooxml file matching pattern."""
    for f in path.glob(pattern):
        if "_ooxml" not in f.stem and not f.name.startswith("~$"):
            return f
    return None


def verify_task(task_id: str, output_dir: Path, tasks_dir: Path, color_output: bool) -> dict:
    """Verify a single task."""
    base_task_id = re.sub(r"_run_\d+$", "", task_id)
    normalized_base = normalize_name(base_task_id)

    agent_output = find_file(output_dir / task_id, "*.xlsx")
    if not agent_output:
        return {"task_id": task_id, "status": "failed", "error": "No agent output", "scores": {}}

    task_dir = None
    for d in tasks_dir.iterdir():
        if d.is_dir():
            normalized_dir = normalize_name(d.name)
            if normalized_base in normalized_dir or normalized_dir in normalized_base:
                task_dir = d
                break

    if not task_dir:
        return {"task_id": task_id, "status": "failed", "error": "Task dir not found", "scores": {}}

    init_path = find_file(task_dir, "*init*.xlsx")

    golden_path = find_file(task_dir, "*golden_data_only*.xlsx")
    if not golden_path:
        golden_path = find_file(task_dir, "*golden*.xlsx")

    if not init_path or not golden_path:
        return {
            "task_id": task_id,
            "status": "failed",
            "error": "Missing init/golden",
            "scores": {},
        }

    scores = {}
    errors = []
    for name, func in VERIFIERS.items():
        try:
            scores[name] = func(
                input_path=str(init_path),
                golden_path=str(golden_path),
                agent_path=str(agent_output),
                color_output=color_output,
            )
        except Exception as e:
            scores[name] = None
            errors.append(f"{name}: {e}")

    has_scores = any(s is not None for s in scores.values())
    if errors and not has_scores:
        return {"task_id": task_id, "status": "error", "error": "; ".join(errors), "scores": scores}
    elif not has_scores:
        return {"task_id": task_id, "status": "no_diffs", "scores": scores}
    else:
        return {"task_id": task_id, "status": "verified", "scores": scores}


def verify_all_tasks(output_dir: Path, tasks_dir: Path, color_output: bool) -> dict:
    """Verify all tasks and return summary."""
    task_ids = [d.name for d in output_dir.iterdir() if d.is_dir()]

    results = []
    counts = {"verified": 0, "failed": 0, "no_diffs": 0}

    for task_id in task_ids:
        result = verify_task(task_id, output_dir, tasks_dir, color_output)
        results.append(result)

        status = result["status"]
        if status in counts:
            counts[status] += 1
        elif status == "error":
            counts["failed"] += 1

        if status in ("error", "failed", "no_diffs"):
            print(f"[{task_id}] {status}: {result.get('error', '')}")
        else:
            print(f"[{task_id}] {status}: {result['scores']}")

    verifier_stats = {}
    for name in VERIFIERS:
        scores = [r["scores"][name] for r in results if r["scores"].get(name) is not None]
        if scores:
            verifier_stats[name] = {
                "count": len(scores),
                "avg": sum(scores) / len(scores),
                "min": min(scores),
                "max": max(scores),
            }

    return {
        "run_id": output_dir.name,
        "total": len(task_ids),
        **counts,
        "verifiers": verifier_stats,
        "results": results,
    }


def verify_outputs(output_dir: Path, tasks_dir: Path, color_output: bool) -> None:
    """Verify all tasks and save summary."""
    start = time.time()
    summary = verify_all_tasks(output_dir, tasks_dir, color_output)
    summary["elapsed_seconds"] = time.time() - start
    summary["tasks_dir"] = str(tasks_dir)

    output_file = output_dir / "_verification.json"
    with open(output_file, "w") as f:
        json.dump(summary, f, indent=2)

    print(f"Verified {summary['total']} tasks in {summary['elapsed_seconds']:.1f}s")
    print(f"  Verified: {summary['verified']}")
    print(f"  No diffs: {summary['no_diffs']}")
    print(f"  Failed: {summary['failed']}")
    if summary.get("verifiers"):
        print("Verifiers:")
        for name, stats in summary["verifiers"].items():
            print(f"  {name}: avg={stats['avg']:.3f} (n={stats['count']})")
    print(f"\nSummary: {output_file}")


# ============================================================================
# Duration Extraction Functions
# ============================================================================


async def download_and_extract_durations(run_id: str, output_dir: Path) -> None:
    """Download run details and extract task durations to CSV.

    Args:
        run_id: Benchmark run ID
        output_dir: Directory containing benchmark outputs (will save metadata and CSV here)
    """
    logger.info("Downloading run details metadata...")

    async with BenchmarkAPIClient(
        base_url=BENCHMARK_API_URL, auth_token=get_benchmark_api_key()
    ) as client:
        await download_run_details(
            run_id=run_id,
            output_path=str(output_dir),
            api_client=client,
            include_trace=False,  # Don't need trace data for duration extraction
        )

    logger.info("Extracting task durations from metadata...")
    extract_durations_from_metadata(output_dir)


def extract_durations_from_metadata(output_dir: Path) -> None:
    """Extract duration data from metadata JSON files and save to CSV.

    Args:
        output_dir: Directory containing _run_metadata_*.json files
    """
    # Find all metadata files
    metadata_files = sorted(output_dir.glob("_run_metadata_*.json"))

    if not metadata_files:
        logger.warning(f"No metadata files found in {output_dir}")
        return

    logger.info(f"Found {len(metadata_files)} metadata files")

    # Extract duration data
    rows = []
    for filepath in metadata_files:
        try:
            with open(filepath) as f:
                data = json.load(f)

            benchmark_run_id = data.get("benchmark_run_id", "unknown")
            task_id = data.get("task_id", "unknown")
            executions = data.get("executions", [])

            # Process each execution (run/trial)
            for idx, execution in enumerate(executions, start=1):
                trial_number = execution.get("metadata", {}).get("trial_number", idx)
                duration_ms = execution.get("duration_ms")
                status = execution.get("status")
                started_at = execution.get("started_at")
                ended_at = execution.get("ended_at")

                # Get verification score if available
                avg_score = execution.get("avg_verification_score")

                # Convert duration to seconds and minutes for readability
                duration_sec = duration_ms / 1000 if duration_ms else None
                duration_min = duration_sec / 60 if duration_sec else None

                rows.append(
                    {
                        "benchmark_run_id": benchmark_run_id,
                        "task_id": task_id,
                        "trial_number": trial_number,
                        "duration_ms": duration_ms,
                        "duration_sec": f"{duration_sec:.2f}" if duration_sec else None,
                        "duration_min": f"{duration_min:.2f}" if duration_min else None,
                        "status": status,
                        "avg_verification_score": avg_score,
                        "started_at": started_at,
                        "ended_at": ended_at,
                    }
                )

        except Exception as e:
            logger.warning(f"Error processing {filepath.name}: {e}")
            continue

    if not rows:
        logger.warning("No duration data extracted")
        return

    # Write to CSV
    output_csv = output_dir / "_task_durations.csv"

    fieldnames = [
        "benchmark_run_id",
        "task_id",
        "trial_number",
        "duration_ms",
        "duration_sec",
        "duration_min",
        "status",
        "avg_verification_score",
        "started_at",
        "ended_at",
    ]

    with open(output_csv, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    logger.info(f"Extracted {len(rows)} task runs")
    logger.info(f"Saved durations to: {output_csv}")

    # Print summary statistics
    durations = [float(row["duration_min"]) for row in rows if row["duration_min"] is not None]
    if durations:
        logger.info("")
        logger.info("=== Duration Summary ===")
        logger.info(f"Total runs: {len(durations)}")
        logger.info(f"Average duration: {sum(durations) / len(durations):.2f} minutes")
        logger.info(f"Min duration: {min(durations):.2f} minutes")
        logger.info(f"Max duration: {max(durations):.2f} minutes")
