#!/usr/bin/env python3
"""Plot category × difficulty matrix comparison: Input vs Output."""

import json
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns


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


def extract_category_difficulty_matrix(
    task_ids: list[str], metadata: dict, valid_categories: set[str]
) -> dict:
    """Extract category × difficulty matrix from task IDs."""
    metadata_by_task = metadata.get("metadata_by_task", {})
    matrix = defaultdict(lambda: defaultdict(int))

    for task_id in task_ids:
        task_data = metadata_by_task.get(task_id, {})
        difficulty = task_data.get("difficulty")
        labels = task_data.get("labels", [])

        valid_labels = [label for label in labels if label in valid_categories]
        for label in valid_labels:
            if difficulty is not None:
                matrix[label][difficulty] += 1

    return matrix


def plot_matrix_comparison(
    input_matrix: dict,
    output_matrix: dict,
    output_path: Path,
    top_n_categories: int = 15,
):
    """Plot category × difficulty matrix: Input vs Output side-by-side."""
    # Get all difficulties
    all_difficulties = set()
    for diff_counts in input_matrix.values():
        all_difficulties.update(diff_counts.keys())
    for diff_counts in output_matrix.values():
        all_difficulties.update(diff_counts.keys())
    difficulties = sorted(all_difficulties)

    # Get top N categories by combined count
    category_totals = defaultdict(int)
    for cat, diff_counts in input_matrix.items():
        category_totals[cat] += sum(diff_counts.values())
    for cat, diff_counts in output_matrix.items():
        category_totals[cat] += sum(diff_counts.values())

    top_categories = sorted(category_totals.items(), key=lambda x: x[1], reverse=True)[
        :top_n_categories
    ]
    category_names = [cat for cat, _ in top_categories]

    # Build matrices
    input_mat = np.zeros((len(category_names), len(difficulties)))
    output_mat = np.zeros((len(category_names), len(difficulties)))

    for i, cat in enumerate(category_names):
        for j, diff in enumerate(difficulties):
            input_mat[i, j] = input_matrix[cat].get(diff, 0)
            output_mat[i, j] = output_matrix[cat].get(diff, 0)

    # Create figure with two subplots
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 12))

    # Left plot: Input (independent scale)
    sns.heatmap(
        input_mat,
        annot=True,
        fmt=".0f",
        cmap="YlOrRd",
        xticklabels=[f"D{d}" for d in difficulties],
        yticklabels=category_names,
        cbar_kws={"label": "Count"},
        ax=ax1,
    )
    ax1.set_xlabel("Difficulty", fontweight="bold")
    ax1.set_ylabel("Category", fontweight="bold")
    ax1.set_title("Input", fontsize=14, fontweight="bold")

    # Right plot: Output (independent scale)
    sns.heatmap(
        output_mat,
        annot=True,
        fmt=".0f",
        cmap="YlOrRd",
        xticklabels=[f"D{d}" for d in difficulties],
        yticklabels=category_names,
        cbar_kws={"label": "Count"},
        ax=ax2,
    )
    ax2.set_xlabel("Difficulty", fontweight="bold")
    ax2.set_ylabel("Category", fontweight="bold")
    ax2.set_title("Output", fontsize=14, fontweight="bold")

    # Overall title
    fig.suptitle(
        "Category × Difficulty Distribution Comparison",
        fontsize=16,
        fontweight="bold",
        y=0.995,
    )

    plt.tight_layout()
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    print(f"✓ Saved {output_path}")
    plt.close()


def main():
    """Generate category × difficulty matrix comparison plot."""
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

    # Extract matrices
    print("\nExtracting category × difficulty matrices...")
    input_matrix = extract_category_difficulty_matrix(input_task_ids, metadata, valid_categories)
    output_matrix = extract_category_difficulty_matrix(
        output_task_ids, metadata, valid_categories
    )

    # Generate plot
    print("\nGenerating comparison plot...")
    plot_matrix_comparison(
        input_matrix,
        output_matrix,
        output_dir / "category_difficulty_matrix_comparison.png",
        top_n_categories=15,
    )

    print("\n✓ Plot generated successfully")


if __name__ == "__main__":
    main()
