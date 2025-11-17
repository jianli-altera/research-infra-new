"""Convert verification_summary.json to CSV format."""

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path


def convert_to_csv(json_path: str, output_path: str | None = None):
    """Convert verification summary JSON to CSV with tasks as rows, runs as columns.

    Args:
        json_path: Path to verification_summary.json
        output_path: Output CSV path (defaults to same dir as JSON)
    """
    json_path = Path(json_path)

    if output_path is None:
        output_path = json_path.parent / "verification_summary.csv"
    else:
        output_path = Path(output_path)

    # Load JSON
    with open(json_path) as f:
        data = json.load(f)

    # Extract results
    results = data.get("results", [])

    if not results:
        print("No results found in JSON")
        return

    # Group by base task name
    tasks = defaultdict(dict)
    verifiers = set()
    runs = set()

    for result in results:
        task_id = result.get("task_id", "")

        # Extract base task name and run number
        match = re.match(r"(.+)_run_(\d+)$", task_id)
        if match:
            base_task = match.group(1)
            run_num = int(match.group(2))
        else:
            base_task = task_id
            run_num = 1

        runs.add(run_num)

        # Store scores for this task/run
        scores = result.get("scores", {})
        for verifier, score in scores.items():
            verifiers.add(verifier)
            tasks[base_task][f"run{run_num}_{verifier}"] = score

    # Sort for consistent ordering
    verifiers = sorted(verifiers)
    runs = sorted(runs)

    # Build column headers: avg_accuracy, run1_accuracy, run2_accuracy, ..., avg_hardcodes, ...
    fieldnames = ["task"]
    for verifier in verifiers:
        fieldnames.append(f"avg_{verifier}")
        for run_num in runs:
            fieldnames.append(f"run{run_num}_{verifier}")

    # Write CSV
    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for task_name in sorted(tasks.keys()):
            row = {"task": task_name}
            row.update(tasks[task_name])

            # Calculate averages for each verifier
            for verifier in verifiers:
                scores = []
                for run_num in runs:
                    key = f"run{run_num}_{verifier}"
                    if key in tasks[task_name] and tasks[task_name][key] is not None:
                        scores.append(tasks[task_name][key])

                if scores:
                    row[f"avg_{verifier}"] = sum(scores) / len(scores)

            writer.writerow(row)

    print(f"Converted {len(tasks)} tasks to CSV: {output_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python convert_verification_to_csv.py <json_path> [output_path]")
        sys.exit(1)

    json_path = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) > 2 else None

    convert_to_csv(json_path, output_path)
