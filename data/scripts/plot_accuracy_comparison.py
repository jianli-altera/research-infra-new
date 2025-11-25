"""
Plot metric comparison between two run directories.
Shows mean metric values with SEM as error bars in x and y directions.
Generates one plot per metric that exists in both datasets.

Usage:
    python plot_accuracy_comparison.py
"""

import json
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

# Load verification data
staging_path = Path("data/generated/staging/_verification.json")
short_prompts_path = Path("data/generated/short_prompts/_verification.json")

with open(staging_path) as f:
    staging_data = json.load(f)

with open(short_prompts_path) as f:
    short_prompts_data = json.load(f)


# Extract task results by base task name (removing _run_N suffix)
def extract_task_base_name(task_id):
    """Extract base task name by removing _run_N suffix."""
    parts = task_id.rsplit("_run_", 1)
    return parts[0] if len(parts) == 2 else task_id


# Discover available metrics in each dataset
staging_metrics = set()
for result in staging_data["results"]:
    if result["status"] == "verified":
        staging_metrics.update(result["scores"].keys())

short_prompts_metrics = set()
for result in short_prompts_data["results"]:
    if result["status"] == "verified":
        short_prompts_metrics.update(result["scores"].keys())

# Find common metrics
common_metrics = staging_metrics & short_prompts_metrics

print(f"Staging metrics: {sorted(staging_metrics)}")
print(f"Short prompts metrics: {sorted(short_prompts_metrics)}")
print(f"Common metrics to plot: {sorted(common_metrics)}")

if not common_metrics:
    print("\nNo common metrics found between datasets. Exiting.")
    exit(1)

print()

# Process each common metric
for metric in sorted(common_metrics):
    print(f"{'=' * 60}")
    print(f"Processing metric: {metric}")
    print(f"{'=' * 60}")

    # Group results by base task name for this metric
    staging_results = defaultdict(list)
    for result in staging_data["results"]:
        if result["status"] == "verified" and result["scores"].get(metric) is not None:
            base_name = extract_task_base_name(result["task_id"])
            staging_results[base_name].append(result["scores"][metric])

    short_prompts_results = defaultdict(list)
    for result in short_prompts_data["results"]:
        if result["status"] == "verified" and result["scores"].get(metric) is not None:
            base_name = extract_task_base_name(result["task_id"])
            short_prompts_results[base_name].append(result["scores"][metric])

    # Find common tasks that have runs in both datasets
    common_tasks = set(staging_results.keys()) & set(short_prompts_results.keys())

    if not common_tasks:
        print(f"No common tasks found for metric '{metric}'. Skipping.\n")
        continue

    print(f"Total common tasks: {len(common_tasks)}")
    print(f"Staging tasks: {len(staging_results)}")
    print(f"Short prompts tasks: {len(short_prompts_results)}")

    # Calculate mean and SEM for each task
    staging_means = []
    staging_sems = []
    staging_counts = []
    short_prompts_means = []
    short_prompts_sems = []
    short_prompts_counts = []

    for task in common_tasks:
        staging_values = staging_results[task]
        short_prompts_values = short_prompts_results[task]

        staging_means.append(np.mean(staging_values))
        staging_sems.append(np.std(staging_values) / np.sqrt(len(staging_values)))
        staging_counts.append(len(staging_values))

        short_prompts_means.append(np.mean(short_prompts_values))
        short_prompts_sems.append(np.std(short_prompts_values) / np.sqrt(len(short_prompts_values)))
        short_prompts_counts.append(len(short_prompts_values))

    # Convert to numpy arrays
    staging_means = np.array(staging_means)
    staging_sems = np.array(staging_sems)
    short_prompts_means = np.array(short_prompts_means)
    short_prompts_sems = np.array(short_prompts_sems)

    # Scale error bars to 0.2 * SEM
    error_scale = 0.2

    # Create scatter plot
    plt.figure(figsize=(10, 10))
    plt.errorbar(
        staging_means,
        short_prompts_means,
        xerr=staging_sems * error_scale,
        yerr=short_prompts_sems * error_scale,
        fmt="o",
        alpha=0.5,
        elinewidth=1,
        capsize=2,
        markersize=4,
    )

    # Add diagonal line (y=x) for reference
    max_val = max(staging_means.max(), short_prompts_means.max())
    min_val = min(staging_means.min(), short_prompts_means.min())
    plt.plot(
        [min_val, max_val], [min_val, max_val], "r--", alpha=0.5, label="y=x (equal performance)"
    )

    metric_title = metric.replace("_", " ").title()
    plt.xlabel(f"Staging {metric_title} (mean)", fontsize=12)
    plt.ylabel(f"Short Prompts {metric_title} (mean)", fontsize=12)
    plt.title(f"Staging vs Short Prompts: {metric_title}\n(error bars = 0.2 × SEM)", fontsize=14)
    plt.grid(True, alpha=0.3)
    plt.legend()

    # Set equal aspect ratio
    plt.axis("equal")
    # Add padding to limits
    padding = (max_val - min_val) * 0.05
    plt.xlim(min_val - padding, max_val + padding)
    plt.ylim(min_val - padding, max_val + padding)

    # Add statistics to plot
    correlation = np.corrcoef(staging_means, short_prompts_means)[0, 1]
    plt.text(
        0.05,
        0.95,
        f"Correlation: {correlation:.3f}\nn={len(common_tasks)}",
        transform=plt.gca().transAxes,
        verticalalignment="top",
        bbox={"boxstyle": "round", "facecolor": "wheat", "alpha": 0.5},
    )

    plt.tight_layout()
    output_filename = Path(__file__).parent / f"staging_vs_short_prompts_{metric}.png"
    plt.savefig(output_filename, dpi=300, bbox_inches="tight")
    print(f"\nPlot saved to: {output_filename}")

    # Print summary statistics
    print("\nSummary Statistics:")
    print(f"Correlation: {correlation:.3f}")
    print(f"Mean staging {metric}: {staging_means.mean():.3f} (std: {staging_means.std():.3f})")
    print(
        f"Mean short_prompts {metric}: {short_prompts_means.mean():.3f} (std: {short_prompts_means.std():.3f})"
    )
    print(f"Mean staging SEM: {staging_sems.mean():.3f}")
    print(f"Mean short_prompts SEM: {short_prompts_sems.mean():.3f}")
    print(f"Mean staging sample size: {np.mean(staging_counts):.1f}")
    print(f"Mean short_prompts sample size: {np.mean(short_prompts_counts):.1f}")

    # Tasks where short_prompts performs better
    better_count = np.sum(short_prompts_means > staging_means)
    print(
        f"\nTasks where short_prompts > staging: {better_count}/{len(common_tasks)} ({100 * better_count / len(common_tasks):.1f}%)"
    )
    print()

    plt.close()

print(f"{'=' * 60}")
print("All plots generated successfully!")
print(f"{'=' * 60}")
