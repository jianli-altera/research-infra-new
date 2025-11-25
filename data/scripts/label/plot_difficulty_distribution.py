#!/usr/bin/env python3
"""Plot difficulty distribution comparison: Input vs Output."""

import json
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


def load_metadata(file_path: Path) -> dict:
    """Load the labeling metadata JSON file."""
    with open(file_path) as f:
        return json.load(f)


def load_valid_categories(domains_file: Path) -> set[str]:
    """Load valid categories from domains.json (excluding tools)."""
    with open(domains_file) as f:
        domains = json.load(f)

    valid_categories = set()
    for domain, categories in domains.items():
        if domain != "tools":
            valid_categories.update(categories)

    return valid_categories


def extract_difficulties(
    task_ids: list[str], metadata: dict, valid_categories: set[str]
) -> list[int]:
    """Extract difficulty values from task IDs."""
    metadata_by_task = metadata.get("metadata_by_task", {})
    difficulties = []

    for task_id in task_ids:
        task_data = metadata_by_task.get(task_id, {})
        difficulty = task_data.get("difficulty")
        labels = task_data.get("labels", [])

        valid_labels = [l for l in labels if l in valid_categories]
        if difficulty is not None and valid_labels:
            difficulties.append(difficulty)

    return difficulties


def plot_difficulty_comparison(
    input_difficulties: list[int],
    output_difficulties: list[int],
    output_path: Path,
):
    """Plot difficulty distribution: Input vs Output."""
    # Get all difficulty levels
    all_difficulties = sorted(set(input_difficulties + output_difficulties))

    # Count occurrences
    input_counter = Counter(input_difficulties)
    output_counter = Counter(output_difficulties)

    # Calculate percentages
    total_input = len(input_difficulties)
    total_output = len(output_difficulties)

    input_pcts = [(input_counter.get(d, 0) / total_input * 100) for d in all_difficulties]
    output_pcts = [(output_counter.get(d, 0) / total_output * 100) for d in all_difficulties]

    # Create single plot
    fig, ax = plt.subplots(figsize=(10, 6))

    x = np.arange(len(all_difficulties))
    width = 0.35

    # Input and Output bars side-by-side
    ax.bar(
        x - width / 2,
        input_pcts,
        width,
        label="Input",
        color="lightblue",
        alpha=0.7,
        edgecolor="black",
    )
    ax.bar(
        x + width / 2,
        output_pcts,
        width,
        label="Output",
        color="coral",
        alpha=0.7,
        edgecolor="black",
    )

    ax.set_xlabel("Difficulty", fontweight="bold")
    ax.set_ylabel("Percentage (%)", fontweight="bold")
    ax.set_title("Difficulty Distribution: Input vs Output", fontsize=14, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(all_difficulties)
    ax.legend()
    ax.grid(axis="y", alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    print(f"✓ Saved {output_path}")
    plt.close()


def main():
    """Generate difficulty distribution comparison plot."""
    # Paths
    script_dir = Path(__file__).parent
    output_dir = script_dir / "output"

    # Input files
    metadata_file = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/good_runs/2025_1030_aggregated_labeling_output/_labeling_metadata.json"
    )
    selected_tasks_file = output_dir / "selected_benchmark_tasks_constrained.json"
    domains_file = Path(__file__).parent.parent.parent / "src" / "task_labeling" / "domains.json"

    print("Loading data...")
    metadata = load_metadata(metadata_file)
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

    # Extract difficulties
    print("\nExtracting difficulty distributions...")
    input_difficulties = extract_difficulties(input_task_ids, metadata, valid_categories)
    output_difficulties = extract_difficulties(output_task_ids, metadata, valid_categories)

    # Generate plot
    print("\nGenerating comparison plot...")
    plot_difficulty_comparison(
        input_difficulties,
        output_difficulties,
        output_dir / "difficulty_distribution_comparison.png",
    )

    print("\n✓ Plot generated successfully")


if __name__ == "__main__":
    main()
