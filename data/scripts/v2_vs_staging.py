"""
Plot metric comparison between v2 and staging runs.
Shows mean metric values with SEM as error bars in x and y directions.
Points are colored based on "Status and comments" column from status.csv.

Usage:
    python plot_v2_vs_staging.py
"""

import json
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Load verification data
v2_path = Path("data/generated/v2/_verification.json")
staging_path = Path("data/generated/staging/_verification.json")
status_csv_path = Path("data/generated/status.csv")

with open(v2_path) as f:
    v2_data = json.load(f)

with open(staging_path) as f:
    staging_data = json.load(f)

# Load status CSV
status_df = pd.read_csv(status_csv_path)
# Clean up the task names - remove 'v2_' prefix and convert to lowercase for matching
status_df["task_clean"] = status_df["task"].str.replace("v2_", "", regex=False).str.lower()

# Define path to task source directory (use pv_v2)
tasks_source_dir = Path("data/sources/pv_v2")


# Function to check if a task has PDF files
def task_has_pdf(task_name):
    """Check if a task directory contains any PDF files."""
    # Try with v2_ prefix first (since pv_v2 directories have v2_ prefix)
    task_dir = tasks_source_dir / f"v2_{task_name}"
    if not task_dir.exists():
        # Try without prefix
        task_dir = tasks_source_dir / task_name
    if not task_dir.exists():
        return False
    return any(task_dir.glob("*.pdf"))


# Extract task results by base task name (removing _run_N suffix and v2_ prefix)
def extract_task_base_name(task_id):
    """Extract base task name by removing _run_N suffix and v2_ prefix."""
    parts = task_id.rsplit("_run_", 1)
    base = parts[0] if len(parts) == 2 else task_id
    # Remove v2_ prefix if present
    base = base.replace("v2_", "", 1) if base.startswith("v2_") else base
    return base.lower()


# Discover available metrics in each dataset
v2_metrics = set()
for result in v2_data["results"]:
    if result["status"] == "verified":
        v2_metrics.update(result["scores"].keys())

staging_metrics = set()
for result in staging_data["results"]:
    if result["status"] == "verified":
        staging_metrics.update(result["scores"].keys())

# Find common metrics
common_metrics = v2_metrics & staging_metrics

print(f"V2 metrics: {sorted(v2_metrics)}")
print(f"Staging metrics: {sorted(staging_metrics)}")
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
    v2_results = defaultdict(list)
    for result in v2_data["results"]:
        if result["status"] == "verified" and result["scores"].get(metric) is not None:
            base_name = extract_task_base_name(result["task_id"])
            v2_results[base_name].append(result["scores"][metric])

    staging_results = defaultdict(list)
    for result in staging_data["results"]:
        if result["status"] == "verified" and result["scores"].get(metric) is not None:
            base_name = extract_task_base_name(result["task_id"])
            staging_results[base_name].append(result["scores"][metric])

    # Find common tasks that have runs in both datasets
    common_tasks = set(v2_results.keys()) & set(staging_results.keys())

    if not common_tasks:
        print(f"No common tasks found for metric '{metric}'. Skipping.\n")
        continue

    print(f"Total common tasks: {len(common_tasks)}")
    print(f"V2 tasks: {len(v2_results)}")
    print(f"Staging tasks: {len(staging_results)}")

    # Calculate mean and SEM for each task, and get status
    v2_means = []
    v2_sems = []
    v2_counts = []
    staging_means = []
    staging_sems = []
    staging_counts = []
    task_statuses = []
    task_names = []

    for task in common_tasks:
        v2_values = v2_results[task]
        staging_values = staging_results[task]

        v2_means.append(np.mean(v2_values))
        v2_sems.append(np.std(v2_values) / np.sqrt(len(v2_values)))
        v2_counts.append(len(v2_values))

        staging_means.append(np.mean(staging_values))
        staging_sems.append(np.std(staging_values) / np.sqrt(len(staging_values)))
        staging_counts.append(len(staging_values))

        # Get status from CSV
        status_row = status_df[status_df["task_clean"] == task]
        if not status_row.empty:
            status = status_row.iloc[0]["Status and comments"]
            task_statuses.append(status if pd.notna(status) else "Unknown")
        else:
            task_statuses.append("Unknown")

        task_names.append(task)

    # Convert to numpy arrays
    v2_means = np.array(v2_means)
    v2_sems = np.array(v2_sems)
    staging_means = np.array(staging_means)
    staging_sems = np.array(staging_sems)

    # Create color map based on status
    # Categories: "Done", "Done with notes", "Not worth fixing", "Unknown/Other"
    status_categories = []
    for status in task_statuses:
        status_lower = str(status).lower()
        if status_lower == "done":
            status_categories.append("Done")
        elif "done" in status_lower and len(status_lower) > 4:
            status_categories.append("Done with notes")
        elif "not worth fixing" in status_lower:
            status_categories.append("Not worth fixing")
        else:
            status_categories.append("Other")

    # Define colors for each category
    color_map = {
        "Done": "#2ecc71",  # green
        "Done with notes": "#f39c12",  # orange
        "Not worth fixing": "#e74c3c",  # red
        "Other": "#95a5a6",  # gray
    }

    colors = [color_map[cat] for cat in status_categories]

    # Scale error bars to 0.2 * SEM
    error_scale = 0.2

    # Create scatter plot
    fig, ax = plt.subplots(figsize=(12, 12))

    # Plot each category separately for legend
    for category, color in color_map.items():
        mask = np.array([cat == category for cat in status_categories])
        if mask.any():
            ax.errorbar(
                staging_means[mask],
                v2_means[mask],
                xerr=staging_sems[mask] * error_scale,
                yerr=v2_sems[mask] * error_scale,
                fmt="o",
                color=color,
                alpha=0.6,
                elinewidth=1,
                capsize=2,
                markersize=6,
                label=f"{category} (n={mask.sum()})",
            )

    # Add diagonal line (y=x) for reference
    max_val = max(staging_means.max(), v2_means.max())
    min_val = min(staging_means.min(), v2_means.min())
    ax.plot(
        [min_val, max_val],
        [min_val, max_val],
        "k--",
        alpha=0.3,
        linewidth=1,
        label="y=x (equal performance)",
    )

    metric_title = metric.replace("_", " ").title()
    ax.set_xlabel(f"Staging {metric_title} (mean)", fontsize=12)
    ax.set_ylabel(f"V2 {metric_title} (mean)", fontsize=12)
    ax.set_title(
        f"V2 vs Staging: {metric_title}\n(error bars = 0.2 × SEM, colored by status)", fontsize=14
    )
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper left", framealpha=0.9)

    # Set equal aspect ratio
    ax.set_aspect("equal")
    # Add padding to limits
    padding = (max_val - min_val) * 0.05
    ax.set_xlim(min_val - padding, max_val + padding)
    ax.set_ylim(min_val - padding, max_val + padding)

    # Add statistics to plot
    correlation = np.corrcoef(staging_means, v2_means)[0, 1]
    stats_text = f"Correlation: {correlation:.3f}\nn={len(common_tasks)}"

    # Count by status
    status_counts = pd.Series(status_categories).value_counts()
    stats_text += "\n\nStatus breakdown:"
    for cat in ["Done", "Done with notes", "Not worth fixing", "Other"]:
        if cat in status_counts:
            stats_text += f"\n{cat}: {status_counts[cat]}"

    ax.text(
        0.98,
        0.02,
        stats_text,
        transform=ax.transAxes,
        verticalalignment="bottom",
        horizontalalignment="right",
        bbox={"boxstyle": "round", "facecolor": "white", "alpha": 0.8},
        fontsize=9,
    )

    plt.tight_layout()
    output_filename = Path(__file__).parent / f"v2_vs_staging_{metric}.png"
    plt.savefig(output_filename, dpi=300, bbox_inches="tight")
    print(f"\nPlot saved to: {output_filename}")

    # Print summary statistics
    print("\nSummary Statistics:")
    print(f"Correlation: {correlation:.3f}")
    print(f"Mean v2 {metric}: {v2_means.mean():.3f} (std: {v2_means.std():.3f})")
    print(f"Mean staging {metric}: {staging_means.mean():.3f} (std: {staging_means.std():.3f})")
    print(f"Mean v2 SEM: {v2_sems.mean():.3f}")
    print(f"Mean staging SEM: {staging_sems.mean():.3f}")
    print(f"Mean v2 sample size: {np.mean(v2_counts):.1f}")
    print(f"Mean staging sample size: {np.mean(staging_counts):.1f}")

    # Tasks where v2 performs better
    better_count = np.sum(v2_means > staging_means)
    print(
        f"\nTasks where v2 > staging: {better_count}/{len(common_tasks)} ({100 * better_count / len(common_tasks):.1f}%)"
    )

    # Performance by status
    print("\nPerformance by status category:")
    for category in ["Done", "Done with notes", "Not worth fixing", "Other"]:
        mask = np.array([cat == category for cat in status_categories])
        if mask.any():
            v2_better = np.sum((v2_means[mask] > staging_means[mask]))
            total = mask.sum()
            print(
                f"  {category}: {v2_better}/{total} tasks where v2 > staging ({100 * v2_better / total:.1f}%)"
            )

    # Export to CSV
    csv_data = []
    for i, task in enumerate(task_names):
        row = {
            "task": task,
            "has_pdf": task_has_pdf(task),
            "status": task_statuses[i],
            "status_category": status_categories[i],
            f"avg_staging_{metric}": staging_means[i],
            f"avg_v2_{metric}": v2_means[i],
        }

        # Add individual staging scores
        staging_vals = staging_results[task]
        for j, val in enumerate(staging_vals, 1):
            row[f"staging_{metric}_run{j}"] = val

        # Add individual v2 scores
        v2_vals = v2_results[task]
        for j, val in enumerate(v2_vals, 1):
            row[f"v2_{metric}_run{j}"] = val

        csv_data.append(row)

    # Create DataFrame and sort by task name
    csv_df = pd.DataFrame(csv_data)
    csv_df = csv_df.sort_values("task")

    # Reorder columns: task, has_pdf, status info, averages, then individual scores
    base_cols = [
        "task",
        "has_pdf",
        "status",
        "status_category",
        f"avg_staging_{metric}",
        f"avg_v2_{metric}",
    ]
    staging_run_cols = sorted(
        [col for col in csv_df.columns if col.startswith(f"staging_{metric}_run")]
    )
    v2_run_cols = sorted([col for col in csv_df.columns if col.startswith(f"v2_{metric}_run")])
    ordered_cols = base_cols + staging_run_cols + v2_run_cols
    csv_df = csv_df[ordered_cols]

    # Save to CSV
    csv_filename = Path(__file__).parent / f"v2_vs_staging_{metric}.csv"
    csv_df.to_csv(csv_filename, index=False)
    print(f"CSV exported to: {csv_filename}")

    print()

    plt.close()

print(f"{'=' * 60}")
print("All plots and CSVs generated successfully!")
print(f"{'=' * 60}")
