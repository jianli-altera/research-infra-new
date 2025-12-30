#!/usr/bin/env python3
"""Unified Chart Benchmark Scorer.

Scores any chart benchmark task against agent output using:
- Property Score (50%): Chart properties match expected (from chart_benchmark_v1.json)
- Data Score (50%): Series values match expected data (from golden.xlsx)

Usage:
    # Score single task
    python score_chart_task.py --task h15 --agent-output /path/to/output.xlsx

    # Score entire benchmark run
    python score_chart_task.py --benchmark-id benchmark_20251226_abc123

Task config is loaded from chart_benchmark_v1.json (in this directory).
Task files (init.xlsx, golden.xlsx) are in shortcut-data/data/sources/chart_benchmark/v1/.
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import from our modules
from src.chart_benchmark.extraction import extract_chart_data
from src.chart_benchmark.scoring import score_data, score_properties

# Configuration
_script_dir = Path(__file__).resolve().parent

# Load .env from research-infra/data/
_env_file = _script_dir.parent.parent / ".env"
load_dotenv(_env_file)

# Data files location (shortcut-data repo)
# Script is at: research-infra/data/src/chart_benchmark/
# Need to go up 4 levels to reach dev/, then into shortcut-data
_env_path = os.getenv("SHORTCUT_DATA_PATH", "")
SHORTCUT_DATA_PATH = (
    Path(_env_path) if _env_path else (_script_dir.parent.parent.parent.parent / "shortcut-data")
)
CHART_BENCHMARK_DATA = SHORTCUT_DATA_PATH / "data" / "sources" / "chart_benchmark"

# Chart benchmark dataset (verification config for all tasks)
CHART_BENCHMARK_DATASET_PATH = _script_dir / "chart_benchmark_v1.json"


def load_chart_benchmark_dataset() -> dict[str, dict]:
    """Load chart benchmark dataset from JSON file.

    Returns dict mapping task_id to task config:
    {
        "h1_combo_dual_axis": {
            "id": "h1_combo_dual_axis",
            "expected_properties": {...},
            "scoring": {...}
        },
        ...
    }
    """
    with open(CHART_BENCHMARK_DATASET_PATH) as f:
        tasks_list = json.load(f)
        return {task["id"]: task for task in tasks_list}


# Lazy-loaded dataset cache
_chart_dataset: dict[str, dict] | None = None


def get_chart_dataset() -> dict[str, dict]:
    """Get chart benchmark dataset (cached)."""
    global _chart_dataset
    if _chart_dataset is None:
        _chart_dataset = load_chart_benchmark_dataset()
    return _chart_dataset


# =============================================================================
# BENCHMARK API CONFIG & DOWNLOAD UTILITIES
# =============================================================================

BENCHMARK_API_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
BENCHMARK_API_KEY = os.getenv("BENCHMARK_API_KEY", "")


def download_from_api(file_path: str, local_path: Path) -> bool:
    """Download a file from the benchmark API's /files/ endpoint.

    Args:
        file_path: Path to file (e.g., "/data/task/benchmark_xxx/task_yyy/outputs/output.xlsx")
        local_path: Local path to save the file

    Returns:
        True if download successful, False otherwise
    """
    import requests

    try:
        # Clean up the path - the API expects path after /files/
        clean_path = file_path.lstrip("/")

        url = f"{BENCHMARK_API_URL}/files/{clean_path}"
        headers = {"Authorization": f"ApiKey {BENCHMARK_API_KEY}"}

        response = requests.get(url, headers=headers, timeout=60)

        if response.status_code != 200:
            print(f"  ERROR downloading from API: HTTP {response.status_code}")
            return False

        # Ensure parent directory exists
        local_path.parent.mkdir(parents=True, exist_ok=True)

        with open(local_path, "wb") as f:
            f.write(response.content)

        return local_path.exists() and local_path.stat().st_size > 0
    except Exception as e:
        print(f"  ERROR downloading from API: {e}")
        return False


# =============================================================================
# BENCHMARK GRADING
# =============================================================================


class BenchmarkExecution:
    """Simple execution record from benchmark API."""

    def __init__(self, task_id: str, execution_id: str, output_files: list[str], status: str):
        self.task_id = task_id
        self.execution_id = execution_id
        self.output_files = output_files
        self.status = status


def query_benchmark_executions(benchmark_run_id: str) -> list[BenchmarkExecution]:
    """Query all executions for a benchmark run from the benchmark API.

    Args:
        benchmark_run_id: The benchmark run ID (e.g., "benchmark_20251226_abc123")

    Returns:
        List of BenchmarkExecution records with task_id and output_files
    """
    import requests

    headers = {"Authorization": f"ApiKey {BENCHMARK_API_KEY}"}

    # First, get the benchmark run summary to get task list
    run_url = f"{BENCHMARK_API_URL}/v1/benchmark-runs/{benchmark_run_id}"
    response = requests.get(run_url, headers=headers, timeout=120)

    if response.status_code != 200:
        print(f"ERROR: Failed to fetch benchmark run: {response.status_code} - {response.text}")
        return []

    run_data = response.json()
    task_runs = run_data.get("task_runs", {})

    executions = []
    for task_id in task_runs.keys():
        # Fetch detailed task execution data
        task_url = f"{BENCHMARK_API_URL}/v1/benchmark-runs/{benchmark_run_id}/{task_id}"
        task_response = requests.get(task_url, headers=headers, timeout=120)

        if task_response.status_code != 200:
            print(f"  WARNING: Failed to fetch task {task_id}: {task_response.status_code}")
            continue

        task_data = task_response.json()
        task_executions = task_data.get("executions", [])

        for exec_data in task_executions:
            output_files = exec_data.get("output_files", [])
            status = exec_data.get("status", "unknown")
            # Use task_id + run index as execution_id
            exec_id = f"{task_id}_run_0"

            executions.append(
                BenchmarkExecution(
                    task_id=task_id,
                    execution_id=exec_id,
                    output_files=output_files,
                    status=status,
                )
            )

    return executions


def find_task_dir_by_id(task_id: str) -> tuple[Path | None, dict | None]:
    """Find task directory by task_id and return (task_dir, task_config).

    Searches shortcut-data/data/sources/chart_benchmark/v1/ for task directories.
    Task ID format: chart_v1_{task_name}

    Returns (task_dir, task_config) or (None, None) if not found.
    task_config comes from chart_benchmark_v1.json dataset.
    """
    # Parse task_id to extract version and task_name
    # Format: chart_v1_h15_trendline -> v1, h15_trendline
    parts = task_id.split("_", 2)  # ['chart', 'v1', 'h15_trendline']
    if len(parts) >= 3:
        version = parts[1]  # v1
        task_name = parts[2]  # h15_trendline

        # Find task directory in shortcut-data (flat structure under v1/)
        task_dir = CHART_BENCHMARK_DATA / version / task_name
        if task_dir.exists():
            # Get config from dataset
            dataset = get_chart_dataset()
            task_config = dataset.get(task_name, {})
            return task_dir, task_config

    return None, None


def find_task_spec_by_id(task_id: str) -> Path | None:
    """Find task spec by task_id - returns task directory path.

    For backwards compatibility, returns the task directory path
    which can be used to find verifier_config.json and golden.xlsx.
    """
    task_dir, _ = find_task_dir_by_id(task_id)
    return task_dir


def score_benchmark_run(benchmark_run_id: str, output_json: bool = False) -> dict:
    """Score all executions in a benchmark run.

    Args:
        benchmark_run_id: The benchmark run ID
        output_json: If True, output results as JSON

    Returns:
        Dictionary with scoring results
    """
    print("=" * 70)
    print(f"CHART BENCHMARK SCORER - Benchmark Run: {benchmark_run_id}")
    print("=" * 70)

    # Query executions
    print("\n=== QUERYING EXECUTIONS ===")
    executions = query_benchmark_executions(benchmark_run_id)
    print(f"Found {len(executions)} executions")

    if not executions:
        print("ERROR: No executions found for this benchmark run")
        return {
            "benchmark_run_id": benchmark_run_id,
            "error": "No executions found",
            "results": [],
        }

    # Create temp directory for downloaded files
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        results = []

        for i, execution in enumerate(executions):
            task_id = execution.task_id
            exec_id = execution.execution_id

            print(f"\n--- [{i + 1}/{len(executions)}] {task_id} ---")

            # Skip if no output files
            if not execution.output_files:
                print("  SKIP: No output files")
                results.append(
                    {
                        "task_id": task_id,
                        "execution_id": exec_id,
                        "status": "no_output",
                        "final_score": 0.0,
                        "property_score": 0.0,
                        "data_score": 0.0,
                    }
                )
                continue

            # Find task directory and verifier config
            task_dir, verifier_config = find_task_dir_by_id(task_id)
            if not task_dir:
                print(f"  SKIP: Task not found for {task_id}")
                results.append(
                    {
                        "task_id": task_id,
                        "execution_id": exec_id,
                        "status": "spec_not_found",
                        "final_score": 0.0,
                        "property_score": 0.0,
                        "data_score": 0.0,
                    }
                )
                continue

            # Download output file from GCS
            output_gcs_path = execution.output_files[0]
            output_local_path = temp_path / f"{task_id}_output.xlsx"

            print(f"  Downloading: {output_gcs_path}")
            if not download_from_api(output_gcs_path, output_local_path):
                print("  SKIP: Download failed")
                results.append(
                    {
                        "task_id": task_id,
                        "execution_id": exec_id,
                        "status": "download_failed",
                        "final_score": 0.0,
                        "property_score": 0.0,
                        "data_score": 0.0,
                    }
                )
                continue

            # Build task_spec from task config (from chart_benchmark_v1.json)
            # Config has nested structure: metadata.expected_properties, metadata.scoring
            metadata = verifier_config.get("metadata", {})
            task_spec = {
                "task_id": task_id,
                "description": verifier_config.get("description", ""),
                "tags": verifier_config.get("tags", []),
                "metadata": {
                    "task_type": metadata.get("task_type", "creation"),
                    "difficulty": metadata.get("difficulty", ""),
                    "difficulty_reason": metadata.get("difficulty_reason", ""),
                    "expected_properties": metadata.get("expected_properties", {}),
                    "scoring": metadata.get("scoring", {}),
                    "predicted_score": metadata.get("predicted_score", {}),
                },
            }

            try:
                score_result = score_task(task_spec, output_local_path, task_dir, quiet=True)
                results.append(
                    {
                        "task_id": task_id,
                        "execution_id": exec_id,
                        "status": "scored",
                        "final_score": score_result["final_score"],
                        "property_score": score_result["property_score"],
                        "data_score": score_result["data_score"],
                    }
                )
                print(
                    f"  Score: {score_result['final_score']:.1f}/10 (prop: {score_result['property_score']:.1f}, data: {score_result['data_score']:.1f})"
                )
            except Exception as e:
                print(f"  ERROR: Scoring failed - {e}")
                results.append(
                    {
                        "task_id": task_id,
                        "execution_id": exec_id,
                        "status": "scoring_error",
                        "error": str(e),
                        "final_score": 0.0,
                        "property_score": 0.0,
                        "data_score": 0.0,
                    }
                )

    # Print summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)

    scored_results = [r for r in results if r["status"] == "scored"]
    if scored_results:
        avg_final = sum(r["final_score"] for r in scored_results) / len(scored_results)
        avg_prop = sum(r["property_score"] for r in scored_results) / len(scored_results)
        avg_data = sum(r["data_score"] for r in scored_results) / len(scored_results)

        print(f"\nScored: {len(scored_results)}/{len(results)} tasks")
        print(f"Average Final Score: {avg_final:.2f}/10")
        print(f"Average Property Score: {avg_prop:.2f}/10")
        print(f"Average Data Score: {avg_data:.2f}/10")

        print("\n| Task ID | Final | Property | Data | Status |")
        print("|---------|-------|----------|------|--------|")
        for r in sorted(results, key=lambda x: x["task_id"]):
            status = r["status"]
            if status == "scored":
                print(
                    f"| {r['task_id'][:30]:30} | {r['final_score']:5.1f} | {r['property_score']:8.1f} | {r['data_score']:4.1f} | ✓ |"
                )
            else:
                print(
                    f"| {r['task_id'][:30]:30} | {'N/A':>5} | {'N/A':>8} | {'N/A':>4} | {status} |"
                )
    else:
        print("\nNo tasks were successfully scored.")

    print("=" * 70)

    output = {
        "benchmark_run_id": benchmark_run_id,
        "total_executions": len(results),
        "scored_count": len(scored_results),
        "average_final_score": avg_final if scored_results else 0.0,
        "average_property_score": avg_prop if scored_results else 0.0,
        "average_data_score": avg_data if scored_results else 0.0,
        "results": results,
    }

    if output_json:
        print("\n" + json.dumps(output, indent=2))

    return output


# =============================================================================
# TASK SCORING
# =============================================================================


def resolve_golden_path(task_spec: dict, task_dir_or_spec_path: Path) -> Path | None:
    """Resolve golden file path.

    Args:
        task_spec: Task specification dict (may have golden_files for old format)
        task_dir_or_spec_path: Either task directory (new format) or task spec JSON path (old format)

    New format: golden.xlsx is in the task directory alongside init.xlsx
    Old format: golden_files path in task_spec JSON
    """
    # New format: task_dir_or_spec_path is a directory containing golden.xlsx
    if task_dir_or_spec_path.is_dir():
        golden_path = task_dir_or_spec_path / "golden.xlsx"
        if golden_path.exists():
            return golden_path

    # Old format: parse golden_files from task_spec
    golden_files = task_spec.get("golden_files", [])
    if golden_files:
        golden_rel = golden_files[0]
        # Parse the path: datasets/chart_benchmark/golden_files/v1/creation/h15_trendline_golden.xlsx
        parts = Path(golden_rel).parts
        if "golden_files" in parts:
            idx = parts.index("golden_files")
            version = parts[idx + 1] if idx + 1 < len(parts) else None
            task_type = parts[idx + 2] if idx + 2 < len(parts) else None
            filename = parts[idx + 3] if idx + 3 < len(parts) else None

            if version and task_type and filename:
                task_name = filename.replace("_golden.xlsx", "")
                shortcut_data_path = (
                    CHART_BENCHMARK_DATA / version / task_type / task_name / "golden.xlsx"
                )
                if shortcut_data_path.exists():
                    return shortcut_data_path

        # Fallback: try old paths
        if task_dir_or_spec_path.is_file():
            repo_root = task_dir_or_spec_path.parent.parent.parent.parent.parent.parent
            golden_path = repo_root / golden_rel
            if golden_path.exists():
                return golden_path

    return None


def score_task(
    task_spec: dict,
    agent_output: Path,
    task_spec_path: Path = None,
    quiet: bool = False,
) -> dict:
    """Score a chart task.

    Args:
        task_spec: Task specification dictionary
        agent_output: Path to agent output Excel file
        task_spec_path: Path to task spec JSON (for resolving golden file)
        quiet: If True, suppress detailed output (for batch scoring)
    """

    def log(msg: str):
        if not quiet:
            print(msg)

    log("=" * 70)
    log(f"CHART BENCHMARK SCORER - {task_spec.get('task_id', 'Unknown')}")
    log("=" * 70)

    metadata = task_spec.get("metadata", {})
    expected_props = metadata.get("expected_properties", {})
    weight_overrides = metadata.get("scoring", {}).get("weights", {})

    log(f"\nTask: {task_spec.get('task_id')}")
    log(f"Difficulty: {metadata.get('difficulty', 'N/A')}")

    # Extract from agent output
    log("\n=== EXTRACTION (Agent Output) ===")
    extraction = extract_chart_data(agent_output, quiet=quiet)
    total_charts = extraction.get("totalCharts", 0)
    log(f"Charts found: {total_charts}")

    if total_charts == 0:
        log("  ERROR: No charts found")
        return {
            "final_score": 0.0,
            "property_score": 0.0,
            "data_score": 0.0,
            "property_details": [],
            "data_details": ["No charts found"],
            "extraction": extraction,
        }

    chart = extraction["charts"][0]
    log(f"  Chart 0: {chart.get('chartName')} ({chart.get('chartTypeName')})")
    log(f"  Series count: {chart.get('seriesCount', 0)}")

    # Extract from golden file for data comparison
    golden_chart = None
    if task_spec_path:
        golden_path = resolve_golden_path(task_spec, task_spec_path)
        if golden_path:
            log(f"\n=== EXTRACTION (Golden File) ===")
            log(f"  Path: {golden_path.name}")
            golden_extraction = extract_chart_data(golden_path, quiet=quiet)
            if golden_extraction.get("totalCharts", 0) > 0:
                golden_chart = golden_extraction["charts"][0]
                log(
                    f"  Chart 0: {golden_chart.get('chartName')} ({golden_chart.get('chartTypeName')})"
                )
                log(f"  Series count: {golden_chart.get('seriesCount', 0)}")
            else:
                log("  WARNING: No charts in golden file")
        else:
            log("\n  WARNING: Golden file not found, data scoring will be partial")

    # Score properties (50%)
    log("\n=== PROPERTY SCORING (50%) ===")
    property_score, property_details = score_properties(chart, expected_props, weight_overrides)

    for prop, score, weight, explanation in property_details:
        status = "PASS" if score >= 1.0 else ("PARTIAL" if score > 0 else "FAIL")
        log(f"  [{status}] {prop}: {explanation} [weight: {weight}]")
    log(f"\n  Property Score: {property_score:.1f}/10")

    # Score data (50%) - compare against golden file
    log("\n=== DATA SCORING (50%) ===")
    data_score, data_details = score_data(chart, golden_chart)
    for detail in data_details:
        log(f"  {detail}")
    log(f"\n  Data Score: {data_score:.1f}/10")

    # Combined
    final_score = (property_score * 0.5) + (data_score * 0.5)
    log("\n=== COMBINED SCORE ===")
    log(f"  Property (50%): {property_score:.1f}/10")
    log(f"  Data (50%): {data_score:.1f}/10")
    log(f"\n  FINAL SCORE: {final_score:.1f}/10")
    log("=" * 70)

    predicted = metadata.get("predicted_score", {})
    if predicted:
        log(f"\nPredicted: {predicted.get('overall', 'N/A')}/10")

    return {
        "final_score": final_score,
        "property_score": property_score,
        "data_score": data_score,
        "property_details": property_details,
        "data_details": data_details,
        "extraction": extraction,
    }


def find_task_by_name(task_name: str, version: str = "v1") -> tuple[Path | None, dict | None]:
    """Find task directory by task name (e.g., 'h15', 'h15_trendline').

    Searches shortcut-data for matching task directories.
    Returns (task_dir, task_config) or (None, None) if not found.
    task_config comes from chart_benchmark_v1.json dataset.
    """
    task_lower = task_name.lower()
    version_dir = CHART_BENCHMARK_DATA / version

    if not version_dir.exists():
        return None, None

    # Get dataset for config lookup
    dataset = get_chart_dataset()

    # Search in flat v1/ directory
    for task_dir in version_dir.iterdir():
        if not task_dir.is_dir():
            continue

        dir_name = task_dir.name.lower()
        # Match exact or prefix (e.g., "h15" matches "h15_trendline")
        if dir_name == task_lower or dir_name.startswith(task_lower + "_"):
            task_config = dataset.get(task_dir.name, {})
            return task_dir, task_config

    return None, None


# =============================================================================
# CLI
# =============================================================================


def main():
    parser = argparse.ArgumentParser(description="Unified Chart Benchmark Scorer")

    # Benchmark run mode (scores all tasks in a benchmark run)
    parser.add_argument("--benchmark-id", type=str, help="Benchmark run ID to score all executions")

    # Single task mode
    parser.add_argument("--task-spec", type=Path, help="Path to task spec JSON")
    parser.add_argument("--task", type=str, help="Task ID (e.g., 'h15')")
    parser.add_argument("--agent-output", type=Path, help="Agent output Excel file")

    parser.add_argument("--json", action="store_true", help="Output as JSON")

    args = parser.parse_args()

    # Mode 1: Score entire benchmark run
    if args.benchmark_id:
        score_benchmark_run(args.benchmark_id, output_json=args.json)
        return

    # Mode 2: Score single task
    if not args.agent_output:
        print("ERROR: --agent-output is required for single task scoring")
        print("Usage: python score_chart_task.py --benchmark-id <run_id>")
        print("   or: python score_chart_task.py --task <task_id> --agent-output <file.xlsx>")
        sys.exit(1)

    if args.task_spec:
        # Old format: task spec JSON file
        task_spec_path = args.task_spec
        with open(task_spec_path) as f:
            task_spec = json.load(f)
        task_dir = task_spec_path
    elif args.task:
        # New format: find task by name in shortcut-data
        task_dir, task_config = find_task_by_name(args.task)
        if not task_dir:
            print(f"ERROR: Task not found for '{args.task}'")
            sys.exit(1)
        # Build task_spec from task config (from chart_benchmark_v1.json)
        # Config has nested structure: metadata.expected_properties, metadata.scoring
        task_id = task_config.get("id", f"chart_v1_{task_dir.name}")
        metadata = task_config.get("metadata", {})
        task_spec = {
            "task_id": task_id,
            "description": task_config.get("description", ""),
            "tags": task_config.get("tags", []),
            "metadata": {
                "task_type": metadata.get("task_type", "creation"),
                "difficulty": metadata.get("difficulty", ""),
                "difficulty_reason": metadata.get("difficulty_reason", ""),
                "expected_properties": metadata.get("expected_properties", {}),
                "scoring": metadata.get("scoring", {}),
                "predicted_score": metadata.get("predicted_score", {}),
            },
        }
    else:
        print("ERROR: Specify --task-spec, --task, or --benchmark-id")
        sys.exit(1)

    if not args.agent_output.exists():
        print(f"ERROR: Agent output not found: {args.agent_output}")
        sys.exit(1)

    results = score_task(task_spec, args.agent_output, task_dir)

    if args.json:
        print(
            json.dumps(
                {
                    "task_id": task_spec.get("task_id"),
                    "final_score": results["final_score"],
                    "property_score": results["property_score"],
                    "data_score": results["data_score"],
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
