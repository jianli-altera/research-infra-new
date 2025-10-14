"""Verify benchmark run outputs from Modal API against golden reference files.

Usage:
  uv run -m bg_agent.programmatic_verification.tests.verify_benchmark_run <run_id>

Examples:
  # Basic verification
  uv run -m bg_agent.programmatic_verification.tests.verify_benchmark_run benchmark_20251006_215542_98e944ac --color-spreadsheetbench

  # With colored output for all verifiers
  uv run -m bg_agent.programmatic_verification.tests.verify_benchmark_run benchmark_20251002_190734_fb73ee9f --color-accuracy --color-hardcodes --color-overwrite --color-placement

  # Verify single task
  uv run -m bg_agent.programmatic_verification.tests.verify_benchmark_run benchmark_20251002_190734_fb73ee9f --run-id Simple_AccDil_Classroom_run_1

  # Verify initial files (sanity check for SpreadsheetBench)
  uv run -m bg_agent.programmatic_verification.tests.verify_benchmark_run benchmark_20251002_190734_fb73ee9f --verify-initial
"""

import argparse
import asyncio
import json
import logging
import os
import statistics
import time
import traceback
from pathlib import Path

from benchmarking.programmatic_verification.tests.download_benchmark_run_tasks import (
    download_benchmark_run_tasks,
)
from benchmarking.programmatic_verification.tests.logging_config import (
    suppress_verification_logging,
)
from benchmarking.programmatic_verification.verifier_definitions.verifier_accuracy import (
    verify as verify_accuracy,
)
from benchmarking.programmatic_verification.verifier_definitions.verifier_hardcodes import (
    verify as verify_hardcodes,
)
from benchmarking.programmatic_verification.verifier_definitions.verifier_overwriting import (
    verify as verify_overwriting,
)
from benchmarking.programmatic_verification.verifier_definitions.verifier_placement import (
    verify as verify_placement,
)
from benchmarking.programmatic_verification.verifier_definitions.verifier_pure_signage import (
    verify as verify_pure_signage,
)
from benchmarking.programmatic_verification.verifier_definitions.verifier_root_cause import (
    verify as verify_root_cause,
)
from benchmarking.programmatic_verification.verifier_definitions.verifier_spreadsheetbench import (
    verify as verify_spreadsheetbench,
)

# Verifier registry mapping names to functions
STANDARD_VERIFIERS = {
    "accuracy": verify_accuracy,
    "hardcodes": verify_hardcodes,
    "overwrite": verify_overwriting,
    "placement": verify_placement,
}

DEBUG_VERIFIERS = {
    "root_cause": verify_root_cause,
    "pure_signage": verify_pure_signage,
}

SPREADSHEET_BENCH_VERIFIER = {
    "spreadsheetbench": verify_spreadsheetbench,
}

ALL_VERIFIERS = {**STANDARD_VERIFIERS, **DEBUG_VERIFIERS, **SPREADSHEET_BENCH_VERIFIER}

# Setup logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

MAX_CONCURRENT_TASKS = 40


def get_filtered_debug_verifiers(args):
    """
    Filter DEBUG_VERIFIERS to only include those where color argument is provided.

    Args:
        args: Parsed command line arguments

    Returns:
        dict: Filtered dictionary of debug verifiers where color arg is True
    """
    filtered_verifiers = {}

    for verifier_name, verify_fn in DEBUG_VERIFIERS.items():
        color_arg = f"debug_{verifier_name}"
        if getattr(args, color_arg, False):
            # Special check for root_cause verifier - require run_id since it's slow
            if verifier_name == "root_cause" and not args.run_id:
                raise ValueError(
                    "The root_cause verifier is slow and requires --run-id to be specified. "
                    "Please provide a specific run ID to analyze with --run-id <id>"
                )
            filtered_verifiers[verifier_name] = verify_fn

    return filtered_verifiers


def create_parser():
    """Create and return the argument parser."""
    parser = argparse.ArgumentParser(description="Verify a benchmark run")
    parser.add_argument(
        "id",
        help="ID of the benchmark run to verify",
        default="benchmark_20250927_003502_b568e48e",
    )
    parser.add_argument(
        "--quiet",
        "-q",
        action="store_true",
        help="Suppress logger output from verification modules",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug mode - raise exceptions instead of catching them",
    )
    # Add color output argument for each verifier
    for verifier_name in ALL_VERIFIERS.keys():
        parser.add_argument(
            f"--color-{verifier_name}",
            action="store_true",
            help=f"Enable colored output for {verifier_name} verification results (output_colored_{verifier_name}.xlsx)",
        )

    # Add debug output argument for each debug verifier
    for verifier_name in DEBUG_VERIFIERS.keys():
        parser.add_argument(
            f"--debug-{verifier_name}",
            action="store_true",
            help=f"Enable debug output for {verifier_name} verification results",
        )

    parser.add_argument(
        "--task-repo",
        help="Path to task repository containing initial and reference files (defaults to output_dir/all_tasks)",
        default=None,
    )
    parser.add_argument(
        "--output-dir",
        help="Output directory for downloaded files",
        default="evals",
    )
    parser.add_argument(
        "--run-id",
        help="Process only a single run with this ID (requires both benchmark ID and run ID)",
        default=None,
    )
    parser.add_argument(
        "--verify-initial",
        action="store_true",
        help="Verify initial files as output (sanity check for SpreadsheetBench tasks)",
    )
    return parser


def get_task_metadata(task_id: str) -> dict:
    """
    Get task metadata from the task definition file.
    """
    dataset = load_spreadsheetbench_dataset()
    return dataset[task_id]


def load_spreadsheetbench_dataset() -> dict[str, dict]:
    """
    Load SpreadsheetBench dataset from JSON file.

    Returns:
        Dict mapping task IDs to task metadata

    Raises:
        FileNotFoundError: If dataset file is not found
    """
    dataset_path = (
        Path(__file__).parent.parent
        / "verifier_definitions"
        / "spreadsheetbench_dataset.json"
    )

    if not dataset_path.exists():
        raise FileNotFoundError(f"SpreadsheetBench dataset not found at {dataset_path}")

    with open(dataset_path) as f:
        dataset_list = json.load(f)
        # Create lookup dict by task ID
        return {str(task["id"]): task for task in dataset_list}


async def verify_single(
    verify_fn,
    verifier_name: str,
    task_id: str,
    file_paths: dict,
    semaphore: asyncio.Semaphore,
    color_output: bool = False,
    task_metadata: dict | None = None,
    debug_mode: bool = False,
) -> dict:
    """
    Atomic async worker to verify a single task with a given verifier function.

    Args:
        verify_fn: Verifier function to run (e.g., verify_accuracy, verify_hardcodes)
        verifier_name: Name of the verifier (e.g., "accuracy", "hardcodes")
        task_id: ID of the task being verified
        file_paths: Dict with 'initial_file', 'reference_file', 'output_file' paths
        semaphore: Semaphore to limit concurrent tasks
        color_output: Enable colored output file generation
        task_metadata: Optional metadata dict for SpreadsheetBench tasks
        debug_mode: If True, raise exceptions instead of catching them

    Returns:
        Dict with 'task_id', 'verifier', 'success', 'score', and 'output_file' or 'error'
    """
    async with semaphore:
        test_id = task_id.split("_run")[0]
        try:
            # All verifiers now accept task_metadata parameter
            score = await asyncio.to_thread(
                verify_fn,
                file_paths["initial_file"],
                file_paths["reference_file"],
                file_paths["output_file"],
                task_metadata,
                color_output,
            )

            if score is None:
                logger.info(
                    f"{task_id} [{verifier_name}] skipped - task cannot be verified"
                )
                return {
                    "task_id": task_id,
                    "verifier": verifier_name,
                    "output_file": file_paths["output_file"],
                    "skipped": True,
                    "success": True,
                }

            logger.info(f"{task_id} [{verifier_name}] score: {score:.3f}")

            return {
                "task_id": task_id,
                "verifier": verifier_name,
                "output_file": file_paths["output_file"],
                "score": score,
                "success": True,
            }
        except Exception as e:
            if debug_mode:
                logger.error(f"{test_id} [{verifier_name}] failed with full traceback:")
                traceback.print_exc()
            logger.error(f"{test_id} [{verifier_name}] failed: {e}")
            return {
                "task_id": task_id,
                "verifier": verifier_name,
                "output_file": file_paths["output_file"],
                "error": str(e),
                "success": False,
            }


async def main_async():
    parser = create_parser()
    args = parser.parse_args()

    # Suppress logging if quiet mode is enabled
    if args.quiet:
        suppress_verification_logging()

    # Determine task repo path
    if args.task_repo:
        task_repo_path = args.task_repo
    else:
        task_repo_path = os.path.join(args.output_dir, "all_tasks")

    logger.info(f"Using task repository: {task_repo_path}")
    logger.info(f"Output directory: {args.output_dir}")

    filtered_debug_verifiers = get_filtered_debug_verifiers(args)

    if not args.verify_initial:
        await download_benchmark_run_tasks(
            run_id=args.id,
            output_dir=args.output_dir,
            quiet=args.quiet,
            task_repo_path=task_repo_path,
            single_task_id=args.run_id,
        )

    # Scan the run directory to discover tasks
    run_dir = os.path.join(args.output_dir, args.id)

    if not os.path.exists(run_dir):
        logger.error(f"Run directory not found: {run_dir}")
        return

    # Discover all task directories and build file paths
    task_files = {}

    # Iterate through benchmark directory to find all task runs
    for task_name in os.listdir(run_dir):
        # Skip if run_id is specified and this isn't the matching task
        if args.run_id and task_name != args.run_id:
            continue

        task_path = os.path.join(run_dir, task_name)

        # Skip non-directories and metadata files
        if not os.path.isdir(task_path) or task_name.startswith("_"):
            continue

        # Check if this is a direct task directory (has output.xlsx)
        output_file = os.path.join(task_path, "output.xlsx")
        if os.path.exists(output_file):
            # This is a shortcut run task directory
            task_id = task_name
            base_task_id = task_id.split("_run")[0]

            # Look for initial and golden files in task repo
            initial_file = os.path.join(task_repo_path, base_task_id, "initial.xlsx")
            reference_file = os.path.join(task_repo_path, base_task_id, "golden.xlsx")

            if os.path.exists(initial_file) and os.path.exists(reference_file):
                task_files[task_id] = {
                    "output_file": output_file,
                    "initial_file": initial_file,
                    "reference_file": reference_file,
                }
        else:
            logger.warning(f"No output.xlsx file found for {task_name}")

    if not task_files:
        logger.info("No tasks found to verify")
        return

    logger.info(f"Found {len(task_files)} tasks to verify")

    logger.info(f"Running verifications ({MAX_CONCURRENT_TASKS} concurrent tasks)")
    start_time = time.time()

    # Load SpreadsheetBench dataset
    spreadsheet_bench_dataset = load_spreadsheetbench_dataset()

    # Create semaphore to limit concurrent tasks
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_TASKS)

    # Track which verifiers are being used
    has_spreadsheet_bench_tasks = False
    has_standard_tasks = False

    # Create atomic verification tasks for each verifier
    tasks = []
    for task_id, file_paths in task_files.items():
        # Extract base task ID (remove _run_X suffix)
        base_task_id = task_id.split("_run")[0]

        # Check if this is a SpreadsheetBench task
        is_spreadsheet_bench_task = "spreadsheet_bench" in task_id.lower()

        # Determine which verifiers to use for this task
        if is_spreadsheet_bench_task:
            has_spreadsheet_bench_tasks = True
            dataset_task_id = base_task_id.split("spreadsheet_bench_")[-1]

            task_metadata = spreadsheet_bench_dataset.get(dataset_task_id)
            if not task_metadata:
                logger.warning(
                    f"No metadata found for SpreadsheetBench task: {base_task_id} (looking for {dataset_task_id})"
                )
                raise ValueError(
                    f"No metadata found for SpreadsheetBench task: {base_task_id} (looking for {dataset_task_id})"
                )
            verifiers_to_run = SPREADSHEET_BENCH_VERIFIER
        else:
            has_standard_tasks = True
            task_metadata = None
            verifiers_to_run = {**STANDARD_VERIFIERS, **filtered_debug_verifiers}

        # If --verify-initial is set, use initial file as output for verification
        verification_file_paths = file_paths.copy()
        if args.verify_initial and is_spreadsheet_bench_task:
            verification_file_paths["output_file"] = file_paths["initial_file"]

        # Create verification tasks for each applicable verifier
        for verifier_name, verify_fn in verifiers_to_run.items():
            color_arg = f"color_{verifier_name}"
            color_output = getattr(args, color_arg, False)

            tasks.append(
                verify_single(
                    verify_fn,
                    verifier_name,
                    task_id,
                    verification_file_paths,
                    semaphore,
                    color_output=color_output,
                    task_metadata=task_metadata,
                    debug_mode=args.debug,
                )
            )

    # Run all tasks concurrently using gather
    results = await asyncio.gather(*tasks)

    # Process results by verifier type - determine which verifiers were actually used
    all_verifier_names = set()
    if has_spreadsheet_bench_tasks:
        all_verifier_names.add("spreadsheetbench")
    if has_standard_tasks:
        all_verifier_names.update(STANDARD_VERIFIERS.keys())
        # Only include debug verifiers that were actually run (based on color args)
        filtered_debug_verifiers = get_filtered_debug_verifiers(args)
        all_verifier_names.update(filtered_debug_verifiers.keys())

    results_by_verifier = {name: {} for name in all_verifier_names}
    failed_verifications = {name: [] for name in all_verifier_names}
    skipped_verifications = {name: [] for name in all_verifier_names}
    excluded_verifications = {name: [] for name in all_verifier_names}

    for result in results:
        verifier = result["verifier"]
        task_id = result["task_id"]
        run_id = os.path.basename(os.path.dirname(result["output_file"]))

        # Check if this is a SpreadsheetBench task with exclude field
        is_excluded = False
        if verifier == "spreadsheetbench":
            base_task_id = task_id.split("_run")[0]
            dataset_task_id = base_task_id.split("spreadsheet_bench_")[-1]
            task_metadata = spreadsheet_bench_dataset.get(dataset_task_id)
            if task_metadata and task_metadata.get("exclude"):
                is_excluded = True
                excluded_verifications[verifier].append(run_id)
                logger.info(
                    f"{task_id} [{verifier}] excluded from score calculation (exclude={task_metadata.get('exclude')})"
                )

        if result["success"]:
            if result.get("skipped"):
                # Task was skipped - don't include in results
                skipped_verifications[verifier].append(run_id)
            else:
                # Task completed with a score
                results_by_verifier[verifier][task_id] = {
                    "run_id": run_id,
                    "score": result["score"],
                    "excluded": is_excluded,
                }
        else:
            failed_verifications[verifier].append(run_id)

    # Calculate statistics per verifier
    stats = {}
    for verifier_name in all_verifier_names:
        verifier_results = results_by_verifier[verifier_name]

        # Calculate scores with and without excluded tasks
        all_scores = [r["score"] for r in verifier_results.values()]
        included_scores = [
            r["score"]
            for r in verifier_results.values()
            if not r.get("excluded", False)
        ]

        total_tasks = len(included_scores)
        total_score = sum(included_scores)
        average_score = total_score / total_tasks if total_tasks > 0 else 0
        median_score = statistics.median(included_scores) if included_scores else 0

        total_tasks_with_excluded = len(all_scores)
        total_score_with_excluded = sum(all_scores)
        average_score_with_excluded = (
            total_score_with_excluded / total_tasks_with_excluded
            if total_tasks_with_excluded > 0
            else 0
        )
        excluded_count = total_tasks_with_excluded - total_tasks

        zero_score_count = sum(1 for score in included_scores if score == 0)
        zero_score_runs = [
            r["run_id"]
            for r in verifier_results.values()
            if r["score"] == 0 and not r.get("excluded", False)
        ]

        stats[verifier_name] = {
            "total_score": round(total_score, 2),
            "total_tasks": total_tasks,
            "average_score": round(average_score, 2),
            "median_score": round(median_score, 2),
            "total_score_with_excluded": round(total_score_with_excluded, 2),
            "total_tasks_with_excluded": total_tasks_with_excluded,
            "average_score_with_excluded": round(average_score_with_excluded, 2),
            "failed_count": len(failed_verifications[verifier_name]),
            "skipped_count": len(skipped_verifications[verifier_name]),
            "excluded_count": excluded_count,
            "zero_score_count": zero_score_count,
            "zero_score_runs": zero_score_runs,
        }

    verification_duration = time.time() - start_time

    # Build per-task results combining all verifiers
    task_results = {}
    for task_id in task_files.keys():
        # Determine which verifiers apply to this task
        is_sb_task = "spreadsheet_bench" in task_id.lower()
        applicable_verifiers = (
            ["spreadsheetbench"]
            if is_sb_task
            else list(STANDARD_VERIFIERS.keys()) + list(DEBUG_VERIFIERS.keys())
        )

        # Check if all applicable verifiers have results for this task
        verifier_data = {
            name: results_by_verifier[name].get(task_id)
            for name in applicable_verifiers
            if name in results_by_verifier
        }

        if verifier_data and all(verifier_data.values()):
            task_result = {"run_id": next(iter(verifier_data.values()))["run_id"]}
            for verifier_name, data in verifier_data.items():
                task_result[f"{verifier_name}_score"] = data["score"]
            task_results[task_id] = task_result

    # Create verification summary JSON
    verification_summary = {
        "benchmark_run_id": args.id,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "verifiers": stats,
        "task_results": task_results,
        "failed_verifications": failed_verifications,
        "skipped_verifications": skipped_verifications,
        "excluded_verifications": excluded_verifications,
        "configuration": {
            "max_concurrent_tasks": MAX_CONCURRENT_TASKS,
            "output_directory": args.output_dir,
            "task_repository": task_repo_path,
            "verification_duration_seconds": round(verification_duration, 2),
            "verify_initial": args.verify_initial,
        },
    }

    # Save verification summary to JSON file
    summary_file = os.path.join(run_dir, "_SUMMARY.json")
    with open(summary_file, "w") as f:
        json.dump(verification_summary, f, indent=2)

    logger.info(f"Verification summary saved to: {summary_file}")

    # Display results
    logger.info("=" * 50)
    for verifier_name, verifier_stats in stats.items():
        logger.info(f"{verifier_name.upper()} VERIFIER:")
        logger.info(f"  Total Score: {verifier_stats['total_score']:.2f}")
        logger.info(f"  Total Tasks: {verifier_stats['total_tasks']}")
        logger.info(f"  Average Score: {verifier_stats['average_score']:.2f}")
        logger.info(f"  Median Score: {verifier_stats['median_score']:.2f}")
        logger.info(
            f"  Average Score (with excluded): {verifier_stats['average_score_with_excluded']:.2f}"
        )
        logger.info(f"  Failed: {verifier_stats['failed_count']}")
        logger.info(f"  Skipped: {verifier_stats['skipped_count']}")
        logger.info(f"  Excluded: {verifier_stats['excluded_count']}")
        logger.info(f"  Zero Scores: {verifier_stats['zero_score_count']}")
        logger.info("-" * 50)

    logger.info(f"Duration: {verification_duration:.2f}s")
    logger.info("=" * 50)


def main():
    """Entry point that runs the async main function."""
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
