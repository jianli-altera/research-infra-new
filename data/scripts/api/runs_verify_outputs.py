#!/usr/bin/env python3
"""Verify agent outputs with colored diffs."""

import json
import re
import time
import warnings
from pathlib import Path

from data.src.core.verification.verifier_accuracy import verify_accuracy
from data.src.core.verification.verifier_hardcodes import verify as verify_hardcodes
from data.src.core.verification.verifier_overwriting import verify as verify_overwriting
from data.src.core.verification.verifier_placement import verify as verify_placement

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

VERIFIERS_ALL = {
    "accuracy": verify_accuracy,
    "hardcodes": verify_hardcodes,
    "overwriting": verify_overwriting,
    "placement": verify_placement,
}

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

    # Find files
    agent_output = find_file(output_dir / task_id, "*.xlsx")
    if not agent_output:
        return {"task_id": task_id, "status": "failed", "error": "No agent output", "scores": {}}

    # Find matching task directory by normalizing both names for comparison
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

    # Prioritize golden_data_only over golden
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

    # Run verifiers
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

    # Determine status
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

        # Print errors
        if status in ("error", "failed", "no_diffs"):
            print(f"[{task_id}] {status}: {result.get('error', '')}")
        else:
            print(f"[{task_id}] {status}: {result['scores']}")

    # Calculate verifier statistics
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


def main(output_dir: Path, tasks_dir: Path, color_output: bool):
    """Verify all tasks and save summary."""
    start = time.time()
    summary = verify_all_tasks(output_dir, tasks_dir, color_output)
    summary["elapsed_seconds"] = time.time() - start
    summary["tasks_dir"] = str(tasks_dir)

    # Save summary
    output_file = output_dir / "_verification.json"
    with open(output_file, "w") as f:
        json.dump(summary, f, indent=2)

    # Print summary
    print(f"Verified {summary['total']} tasks in {summary['elapsed_seconds']:.1f}s")
    print(f"  Verified: {summary['verified']}")
    print(f"  No diffs: {summary['no_diffs']}")
    print(f"  Failed: {summary['failed']}")
    if summary.get("verifiers"):
        print("Verifiers:")
        for name, stats in summary["verifiers"].items():
            print(f"  {name}: avg={stats['avg']:.3f} (n={stats['count']})")
    print(f"\nSummary: {output_file}")


if __name__ == "__main__":
    """
    Example usage:
        uv run -m data.scripts.api.runs_verify_outputs
    """

    # Configuration
    output_dir = Path("local_data/ssb_verified_1116")
    tasks_dir = Path("local_data/pv_release_v21")
    color_output = False

    main(output_dir, tasks_dir, color_output)
