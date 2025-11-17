#!/usr/bin/env python3
"""Plot source distribution comparison: Input vs Output and Desired vs Output."""

import json
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


def load_metadata(file_path: Path) -> dict:
    """Load the labeling metadata JSON file."""
    with open(file_path) as f:
        return json.load(f)


def load_source_weights(file_path: Path) -> dict:
    """Load source weights from JSON."""
    with open(file_path) as f:
        return json.load(f)


def flatten_source_weights(source_weights: dict) -> dict[str, float]:
    """Flatten nested source weights structure."""
    flat_weights = {}
    for key, value in source_weights.items():
        if isinstance(value, dict):
            for sub_key, sub_value in value.items():
                flat_weights[sub_key] = sub_value
        else:
            flat_weights[key] = value
    return flat_weights


def extract_source_from_task_id(
    task_id: str, source_weights_flat: dict[str, float] | None = None
) -> str:
    """Extract source template/folder name from task ID."""
    if "__" in task_id:
        parts = task_id.split("__")
        folder_part = parts[1] if len(parts) > 1 else ""

        if source_weights_flat:
            for source_key in source_weights_flat.keys():
                if source_key.lower() in folder_part.lower():
                    return source_key

    parts = task_id.split("_run_")
    if parts:
        return parts[0]

    return "unknown"


def load_valid_categories(domains_file: Path) -> set[str]:
    """Load valid categories from domains.json (excluding tools)."""
    with open(domains_file) as f:
        domains = json.load(f)

    valid_categories = set()
    for domain, categories in domains.items():
        if domain != "tools":
            valid_categories.update(categories)

    return valid_categories


def calculate_target_counts(weights: dict[str, float], n_tasks: int) -> dict[str, float]:
    """Calculate target counts from weights."""
    total_weight = sum(weights.values())
    return {key: (weight / total_weight) * n_tasks for key, weight in weights.items()}


def extract_source_counts(
    task_ids: list[str],
    metadata: dict,
    valid_categories: set[str],
    source_weights_flat: dict[str, float],
) -> Counter:
    """Extract source counts from task IDs."""
    metadata_by_task = metadata.get("metadata_by_task", {})
    source_counts = Counter()

    for task_id in task_ids:
        task_data = metadata_by_task.get(task_id, {})
        difficulty = task_data.get("difficulty")
        labels = task_data.get("labels", [])
        source = extract_source_from_task_id(task_id, source_weights_flat)

        valid_labels = [l for l in labels if l in valid_categories]
        if difficulty is not None and valid_labels:
            source_counts[source] += 1

    return source_counts


def plot_source_comparison(
    input_counts: Counter,
    output_counts: Counter,
    desired_counts: dict[str, float],
    output_path: Path,
    top_n: int = 20,
):
    """Plot source distribution: Desired vs Input and Desired vs Output side-by-side."""
    # Get top N sources by output counts (descending)
    all_keys = [k for k, _ in output_counts.most_common(top_n)]

    # Calculate proportions
    total_input = sum(input_counts.values())
    total_output = sum(output_counts.values())
    total_desired = sum(desired_counts.values())

    input_pcts = [
        (input_counts.get(k, 0) / total_input * 100) if total_input > 0 else 0 for k in all_keys
    ]
    output_pcts = [
        (output_counts.get(k, 0) / total_output * 100) if total_output > 0 else 0
        for k in all_keys
    ]
    desired_pcts = [
        (desired_counts.get(k, 0) / total_desired * 100) if total_desired > 0 else 0
        for k in all_keys
    ]

    # Create figure with two subplots
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(20, 8))

    x = np.arange(len(all_keys))
    width = 0.35

    # Left plot: Desired vs Input
    ax1.bar(x - width / 2, desired_pcts, width, label="Desired", color="steelblue", alpha=0.7)
    ax1.bar(x + width / 2, input_pcts, width, label="Input", color="lightblue", alpha=0.7)

    ax1.set_xlabel("Source", fontweight="bold")
    ax1.set_ylabel("Percentage (%)", fontweight="bold")
    ax1.set_title("Desired vs Input", fontsize=14, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(all_keys, rotation=45, ha="right")
    ax1.legend()
    ax1.grid(axis="y", alpha=0.3)

    # Right plot: Desired vs Output
    ax2.bar(x - width / 2, desired_pcts, width, label="Desired", color="steelblue", alpha=0.7)
    ax2.bar(x + width / 2, output_pcts, width, label="Output", color="coral", alpha=0.7)

    ax2.set_xlabel("Source", fontweight="bold")
    ax2.set_ylabel("Percentage (%)", fontweight="bold")
    ax2.set_title("Desired vs Output", fontsize=14, fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels(all_keys, rotation=45, ha="right")
    ax2.legend()
    ax2.grid(axis="y", alpha=0.3)

    # Sync y-axis limits for both subplots
    max_y = max(max(input_pcts + output_pcts + desired_pcts), ax1.get_ylim()[1], ax2.get_ylim()[1])
    ax1.set_ylim(0, max_y)
    ax2.set_ylim(0, max_y)

    # Overall title
    fig.suptitle("Source Distribution Comparison", fontsize=16, fontweight="bold", y=0.98)

    plt.tight_layout()
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    print(f"✓ Saved {output_path}")
    plt.close()


def main():
    """Generate source distribution comparison plot."""
    # Paths
    script_dir = Path(__file__).parent
    input_dir = script_dir / "input"
    output_dir = script_dir / "output"

    # Input files
    metadata_file = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/good_runs/2025_1030_aggregated_labeling_output/_labeling_metadata.json"
    )
    selected_tasks_file = output_dir / "selected_benchmark_tasks_constrained.json"
    source_weights_file = input_dir / "source_weights_ssb_v2.json"
    domains_file = Path(__file__).parent.parent.parent / "src" / "task_labeling" / "domains.json"

    print("Loading data...")
    metadata = load_metadata(metadata_file)
    source_weights = load_source_weights(source_weights_file)
    source_weights_flat = flatten_source_weights(source_weights)
    valid_categories = load_valid_categories(domains_file)

    # Get all valid task IDs (input)
    metadata_by_task = metadata.get("metadata_by_task", {})
    input_task_ids = []
    for task_id, task_data in metadata_by_task.items():
        difficulty = task_data.get("difficulty")
        labels = task_data.get("labels", [])
        valid_labels = [l for l in labels if l in valid_categories]
        if difficulty is not None and valid_labels:
            input_task_ids.append(task_id)

    print(f"Total valid tasks (input): {len(input_task_ids)}")

    # Load selected tasks (output)
    if not selected_tasks_file.exists():
        print(f"Error: {selected_tasks_file} not found. Run selection script first.")
        return

    with open(selected_tasks_file) as f:
        selected_data = json.load(f)
        output_task_ids = selected_data.get("task_ids", [])

    print(f"Selected tasks (output): {len(output_task_ids)}")

    # Extract counts
    print("\nExtracting source distributions...")
    input_counts = extract_source_counts(
        input_task_ids, metadata, valid_categories, source_weights_flat
    )
    output_counts = extract_source_counts(
        output_task_ids, metadata, valid_categories, source_weights_flat
    )

    # Calculate desired distribution
    desired_counts = calculate_target_counts(source_weights_flat, len(output_task_ids))

    # Generate plot
    print("\nGenerating comparison plot...")
    plot_source_comparison(
        input_counts,
        output_counts,
        desired_counts,
        output_dir / "source_comparison.png",
        top_n=20,
    )

    print("\n✓ Plot generated successfully")


if __name__ == "__main__":
    main()
