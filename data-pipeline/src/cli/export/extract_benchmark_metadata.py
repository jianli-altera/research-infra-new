#!/usr/bin/env python3
"""
Extract benchmark metadata and create train/test split CSV.

This script:
1. Fetches benchmark run data from API (task scores, execution details)
2. Fetches v23 task IDs from API (test set)
3. Matches benchmark tasks to v23 tasks
4. Generates a CSV with metadata for each task

Usage:
    python extract_benchmark_metadata.py \
        --benchmark-id benchmark_20251205_ede9f9c5 \
        --api-key YOUR_API_KEY \
        --output-dir ./output

    # With custom test tag
    python extract_benchmark_metadata.py \
        --benchmark-id benchmark_20251205_ede9f9c5 \
        --api-key YOUR_API_KEY \
        --test-tag pv_release_v23 \
        --output-dir ./output
"""

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

import httpx

# Benchmark API configuration
BENCHMARK_API_URL = (
    "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
)


def fetch_tasks_by_tag(tag: str, api_key: str) -> Dict[str, Dict]:
    """
    Fetch task IDs from the benchmark API by tag.

    Args:
        tag: Tag to filter tasks by (e.g., "pv_release_v21")
        api_key: API key for authentication

    Returns:
        Dict mapping task_id to task info
    """
    headers = {"Authorization": f"ApiKey {api_key}"}
    tasks = {}
    page = 1
    page_size = 100

    with httpx.Client(timeout=60) as client:
        while True:
            response = client.get(
                f"{BENCHMARK_API_URL}/v1/tasks",
                headers=headers,
                params={
                    "tags": tag,
                    "include_inactive": "false",
                    "page": page,
                    "page_size": page_size,
                },
            )
            response.raise_for_status()
            data = response.json()

            for task in data.get("tasks", []):
                task_id = task.get("task_id")
                if task_id:
                    tasks[task_id] = task

            if not data.get("has_more", False):
                break
            page += 1

    return tasks


def fetch_benchmark_run(benchmark_id: str, api_key: str) -> Dict:
    """
    Fetch benchmark run details including task scores.

    Args:
        benchmark_id: Benchmark run ID
        api_key: API key for authentication

    Returns:
        Benchmark run data dict
    """
    headers = {"Authorization": f"ApiKey {api_key}"}

    with httpx.Client(timeout=120) as client:
        response = client.get(
            f"{BENCHMARK_API_URL}/v1/benchmark-runs/{benchmark_id}",
            headers=headers,
        )
        response.raise_for_status()
        return response.json()


def extract_prefix_from_tag(tag: str) -> str:
    """
    Extract the version prefix from a tag name.

    e.g., "pv_release_v21" -> "v21_"
          "pv_release_v23" -> "v23_"
    """
    # Extract version number from tag like "pv_release_v21"
    if "_v" in tag:
        version = tag.split("_v")[-1]
        return f"v{version}_"
    return ""


def match_task_to_test_set(
    task_id: str, test_tasks: Dict[str, Dict], prefix: str
) -> Optional[str]:
    """
    Match a benchmark task ID to a test set task ID.

    Test tasks have a prefix (e.g., "v21_"), so we check if "{prefix}{task_id}" exists.
    """
    test_task_id = f"{prefix}{task_id}"
    if test_task_id in test_tasks:
        return test_task_id
    return None


def extract_benchmark_metadata(
    benchmark_id: str,
    api_key: str,
    output_dir: str,
    test_tag: str = "pv_release_v23",
) -> Dict:
    """
    Extract benchmark metadata and create train/test split CSV.

    Args:
        benchmark_id: Benchmark run ID
        api_key: API key for authentication
        output_dir: Output directory for results
        test_tag: Tag to identify test set tasks (default: pv_release_v21)

    Returns:
        Summary dict with counts and stats
    """
    print("=" * 80)
    print("BENCHMARK METADATA EXTRACTION")
    print("=" * 80)
    print(f"Benchmark: {benchmark_id}")
    print(f"Test tag: {test_tag}")
    print(f"Output dir: {output_dir}")
    print()

    # Create output directory
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # Extract prefix from tag (e.g., "pv_release_v21" -> "v21_")
    test_prefix = extract_prefix_from_tag(test_tag)
    print(f"Using prefix '{test_prefix}' for matching")

    # Fetch test set tasks
    print(f"Fetching tasks with tag '{test_tag}'...")
    test_tasks = fetch_tasks_by_tag(test_tag, api_key)
    print(f"  Found {len(test_tasks)} tasks with tag '{test_tag}'")

    # Fetch benchmark run data
    print(f"\nFetching benchmark run data for '{benchmark_id}'...")
    benchmark_data = fetch_benchmark_run(benchmark_id, api_key)

    task_runs = benchmark_data.get("task_runs", {})
    task_score_details = benchmark_data.get("task_score_details", {})
    execution_statuses = benchmark_data.get("status_by_execution_id", {})

    print(f"  Found {len(task_runs)} unique tasks")
    print(f"  Found {len(task_score_details)} tasks with scores")
    print(f"  Found {len(execution_statuses)} executions")

    # Build metadata for each task
    print("\nBuilding task metadata...")
    task_metadata = []
    test_count = 0
    train_count = 0

    for task_id, task_run in task_runs.items():
        # Get score info
        score_info = task_score_details.get(task_id, {})
        avg_score = score_info.get("avg_programmatic_score")
        score_stats = score_info.get("score_stats_by_type", {})
        accuracy_stats = score_stats.get("accuracy_verification", {})

        # Get execution info
        total_executions = task_run.get("total_executions", 0)
        execution_summary = task_run.get("execution_summary", {})
        completed = execution_summary.get("completed", 0)

        # Match to test set task
        test_task_id = match_task_to_test_set(task_id, test_tasks, test_prefix)
        is_test = test_task_id is not None
        split = "test" if is_test else "train"

        if is_test:
            test_count += 1
        else:
            train_count += 1

        metadata = {
            "benchmark_id": benchmark_id,
            "task_id": task_id,
            "test_task_id": test_task_id or "",
            "split": split,
            "is_test": is_test,
            "avg_score": avg_score if avg_score is not None else "",
            "accuracy_avg": accuracy_stats.get("avg", ""),
            "accuracy_min": accuracy_stats.get("min", ""),
            "accuracy_max": accuracy_stats.get("max", ""),
            "accuracy_count": accuracy_stats.get("count", ""),
            "total_executions": total_executions,
            "completed_executions": completed,
            "task_status": task_run.get("status", ""),
        }
        task_metadata.append(metadata)

    print(f"  Test tasks: {test_count}")
    print(f"  Train tasks: {train_count}")

    # Sort by split (test first), then by task_id
    task_metadata.sort(key=lambda x: (0 if x["is_test"] else 1, x["task_id"]))

    # Save CSV
    csv_file = output_path / f"{benchmark_id}_task_metadata.csv"
    fieldnames = [
        "benchmark_id",
        "task_id",
        "test_task_id",
        "split",
        "is_test",
        "avg_score",
        "accuracy_avg",
        "accuracy_min",
        "accuracy_max",
        "accuracy_count",
        "total_executions",
        "completed_executions",
        "task_status",
    ]

    with open(csv_file, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(task_metadata)

    print(f"\nSaved task metadata CSV to: {csv_file}")

    # Save test tasks reference
    test_tasks_file = output_path / f"{test_tag}_tasks.json"
    with open(test_tasks_file, "w") as f:
        json.dump(
            {
                "tag": test_tag,
                "prefix": test_prefix,
                "task_ids": list(test_tasks.keys()),
                "count": len(test_tasks),
            },
            f,
            indent=2,
        )
    print(f"Saved test tasks reference to: {test_tasks_file}")

    # Save summary
    summary = {
        "benchmark_id": benchmark_id,
        "test_tag": test_tag,
        "test_prefix": test_prefix,
        "total_tasks": len(task_metadata),
        "test_tasks": test_count,
        "train_tasks": train_count,
        "test_tasks_available": len(test_tasks),
        "benchmark_status": benchmark_data.get("status"),
        "avg_programmatic_score": benchmark_data.get("avg_programmatic_score"),
        "total_executions": benchmark_data.get("total_executions"),
        "created_at": benchmark_data.get("created_at"),
        "created_by": benchmark_data.get("created_by"),
        "processed_at": datetime.now(timezone.utc).isoformat(),
    }

    summary_file = output_path / f"{benchmark_id}_summary.json"
    with open(summary_file, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"Saved summary to: {summary_file}")

    # Print summary table
    print()
    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Total tasks:    {len(task_metadata)}")
    print(f"Test tasks:     {test_count} (matching {test_tag})")
    print(f"Train tasks:    {train_count}")
    print(f"Avg score:      {benchmark_data.get('avg_programmatic_score', 'N/A')}")
    print()

    # Print test tasks
    print(f"TEST TASKS (matching {test_tag}):")
    for meta in task_metadata:
        if meta["is_test"]:
            score = meta["avg_score"]
            score_str = f"{score:.2f}" if isinstance(score, (int, float)) else "N/A"
            print(
                f"  {meta['task_id']:50s} -> {meta['test_task_id']:55s} (score: {score_str})"
            )

    print()
    print(f"TRAIN TASKS: {train_count} tasks (see CSV for details)")

    return summary


def main():
    parser = argparse.ArgumentParser(
        description="Extract benchmark metadata and create train/test split CSV",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Extract metadata for a benchmark
  %(prog)s \\
    --benchmark-id benchmark_20251205_ede9f9c5 \\
    --api-key YOUR_API_KEY \\
    --output-dir ./output

  # With custom test tag
  %(prog)s \\
    --benchmark-id benchmark_20251205_ede9f9c5 \\
    --api-key YOUR_API_KEY \\
    --test-tag pv_release_v21 \\
    --output-dir ./output
        """,
    )

    parser.add_argument(
        "--benchmark-id",
        required=True,
        help="Benchmark ID to process",
    )
    parser.add_argument(
        "--api-key",
        required=True,
        help="API key for benchmark API",
    )
    parser.add_argument(
        "--output-dir",
        default="./output",
        help="Output directory for results (default: ./output)",
    )
    parser.add_argument(
        "--test-tag",
        default="pv_release_v23",
        help="Tag to identify test set tasks (default: pv_release_v23)",
    )

    args = parser.parse_args()

    extract_benchmark_metadata(
        benchmark_id=args.benchmark_id,
        api_key=args.api_key,
        output_dir=args.output_dir,
        test_tag=args.test_tag,
    )


if __name__ == "__main__":
    main()
