#!/usr/bin/env python3
"""Analyze SSB v2 tasks performance and comparison to v1."""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

# Paths
input_dir = Path("src/spreadsheetbench/ssb_v2/inputs")
output_dir = Path("src/spreadsheetbench/ssb_v2/outputs")
output_dir.mkdir(exist_ok=True)

v2_csv = input_dir / "ssb_v2.csv"
v1_csv = input_dir / "ssb_v1.csv"
l1_assignments_csv = input_dir / "l1_assignments.csv"
l2_assignments_csv = input_dir / "l2_assignments.csv"

# Load data
v2 = pd.read_csv(v2_csv)
v1 = pd.read_csv(v1_csv)
l1_assignments = pd.read_csv(l1_assignments_csv)
l2_assignments = pd.read_csv(l2_assignments_csv)

# Calculate success rates (ignoring empty cells)
v2["success_rate"] = v2[["run_1", "run_2", "run_3"]].mean(axis=1)
v1["success_rate"] = v1[["run_1", "run_2", "run_3"]].mean(axis=1)

# Create assignments lookup (task_id -> grader name)
# Handle BOM in CSV if present and normalize names
l1_assignments.columns = l1_assignments.columns.str.replace("\ufeff", "")
l2_assignments.columns = l2_assignments.columns.str.replace("\ufeff", "")

# Normalize grader names: strip whitespace and capitalize consistently
l1_assignments["Name"] = l1_assignments["Name"].str.strip().str.title()
l2_assignments["Name"] = l2_assignments["Name"].str.strip().str.title()

l1_grader_map = dict(zip(l1_assignments["Task ID"], l1_assignments["Name"], strict=False))
l2_grader_map = dict(zip(l2_assignments["Task ID"], l2_assignments["Name"], strict=False))

v2["l1_grader"] = v2["task_id"].astype(str).map(l1_grader_map)
v1["l1_grader"] = v1["task_id"].astype(str).map(l1_grader_map)
v2["l2_grader"] = v2["task_id"].astype(str).map(l2_grader_map)
v1["l2_grader"] = v1["task_id"].astype(str).map(l2_grader_map)

# Filter to only include tasks that are present in both datasets
common_task_ids = set(v2["task_id"]) & set(v1["task_id"])
v2_common = v2[v2["task_id"].isin(common_task_ids)].copy()
v1_common = v1[v1["task_id"].isin(common_task_ids)].copy()

# Summary metrics
summary = []
summary.append("=" * 60)
summary.append("SSB v2 Success Rate Analysis")
summary.append("=" * 60)
summary.append(f"\nTotal tasks in v2: {len(v2)}")
summary.append(f"Total tasks in v1: {len(v1)}")
summary.append(f"Tasks in both v1 and v2: {len(common_task_ids)}")
summary.append(f"\nAverage success rate (v2): {v2['success_rate'].mean():.2%}")
summary.append(f"Median success rate (v2): {v2['success_rate'].median():.2%}")
summary.append("\nFor comparison:")
summary.append(f"Average success rate (v1): {v1['success_rate'].mean():.2%}")
summary.append(f"Median success rate (v1): {v1['success_rate'].median():.2%}")

# Distribution by success rate
summary.append("\n" + "-" * 60)
summary.append("Distribution by Success Rate (v2):")
summary.append("-" * 60)
for rate in [0.0, 1 / 3, 2 / 3, 1.0]:
    count_v2 = (abs(v2["success_rate"] - rate) < 0.01).sum()
    count_v1 = (abs(v1["success_rate"] - rate) < 0.01).sum()
    summary.append(
        f"{rate:.0%} success: {count_v2:3d} tasks v2 ({count_v2 / len(v2) * 100:5.1f}%) | "
        f"{count_v1:3d} tasks v1 ({count_v1 / len(v1) * 100:5.1f}%)"
    )

# Task improvement/degradation analysis for common tasks
summary.append("\n" + "-" * 60)
summary.append("Performance Changes (v1 → v2) for Common Tasks:")
summary.append("-" * 60)

# Merge common tasks to compare
v1_common_sorted = v1_common.sort_values("task_id").reset_index(drop=True)
v2_common_sorted = v2_common.sort_values("task_id").reset_index(drop=True)
comparison = pd.DataFrame(
    {
        "task_id": v1_common_sorted["task_id"],
        "v1_success": v1_common_sorted["success_rate"],
        "v2_success": v2_common_sorted["success_rate"],
    }
)
comparison["change"] = comparison["v2_success"] - comparison["v1_success"]

improved = comparison[comparison["change"] > 0.01]
degraded = comparison[comparison["change"] < -0.01]
same = comparison[abs(comparison["change"]) <= 0.01]

summary.append(
    f"Tasks improved (v2 > v1):  {len(improved):3d} ({len(improved) / len(comparison) * 100:5.1f}%)"
)
summary.append(
    f"Tasks degraded (v2 < v1):  {len(degraded):3d} ({len(degraded) / len(comparison) * 100:5.1f}%)"
)
summary.append(
    f"Tasks unchanged:          {len(same):3d} ({len(same) / len(comparison) * 100:5.1f}%)"
)


def calc_grader_stats(group):
    return pd.Series(
        {
            "avg_success": group.mean(),
            "count": len(group),
            "fraction_nonzero": (group > 0).sum() / len(group),
        }
    )


def analyze_grader_performance(v1_data, v2_data, grader_col, level_name):
    """Analyze grader performance for L1 or L2."""
    # Filter to common tasks between v1 and v2
    v2_graded = v2_data[v2_data["task_id"].isin(common_task_ids)].copy()
    v1_graded = v1_data[v1_data["task_id"].isin(common_task_ids)].copy()

    grader_stats_v2 = (
        v2_graded.groupby(grader_col)["success_rate"].apply(calc_grader_stats).unstack()
    )
    grader_stats_v1 = (
        v1_graded.groupby(grader_col)["success_rate"].apply(calc_grader_stats).unstack()
    )

    # Only include graders who have tasks in both v1 and v2
    common_graders = list(set(grader_stats_v1.index) & set(grader_stats_v2.index))

    if not common_graders:
        return None, None

    grader_comparison = pd.DataFrame(
        {
            "v1_avg": grader_stats_v1.loc[common_graders, "avg_success"],
            "v2_avg": grader_stats_v2.loc[common_graders, "avg_success"],
            "v1_count": grader_stats_v1.loc[common_graders, "count"],
            "v2_count": grader_stats_v2.loc[common_graders, "count"],
        }
    )

    grader_comparison["change"] = grader_comparison["v2_avg"] - grader_comparison["v1_avg"]
    grader_comparison = grader_comparison.sort_values("v2_avg", ascending=False)

    # Generate summary text
    section = []
    section.append(f"\n{level_name} Grader Performance (v1 → v2) - Common Tasks Only:")
    section.append("-" * 60)

    for grader in grader_comparison.index:
        if pd.notna(grader):
            row = grader_comparison.loc[grader]
            change_str = f"{row['change']:+.1%}"
            section.append(
                f"{grader:15s}: v1 {row['v1_avg']:.1%} ({int(row['v1_count'])}) → "
                f"v2 {row['v2_avg']:.1%} ({int(row['v2_count'])}) | {change_str}"
            )

    # Show graders only in v2
    v2_only_graders = set(grader_stats_v2.index) - set(common_graders)
    if v2_only_graders:
        section.append(f"\n{level_name} Graders Only in v2:")
        section.append("-" * 60)
        for grader in sorted(v2_only_graders):
            if pd.notna(grader):
                row = grader_stats_v2.loc[grader]
                section.append(
                    f"{grader:15s}: v2 {row['avg_success']:.1%} ({int(row['count'])} tasks)"
                )

    return grader_comparison, "\n".join(section)


# Analyze L1 graders
l1_comparison, l1_summary = analyze_grader_performance(v1, v2, "l1_grader", "L1")
if l1_summary:
    summary.append("\n" + "=" * 60)
    summary.append(l1_summary)

# Analyze L2 graders
l2_comparison, l2_summary = analyze_grader_performance(v1, v2, "l2_grader", "L2")
if l2_summary:
    summary.append("\n" + "=" * 60)
    summary.append(l2_summary)

# Write summary
summary_text = "\n".join(summary)
(output_dir / "analysis_summary.txt").write_text(summary_text)
print(summary_text)

# Plot 1: Distribution comparison (v1 vs v2) as grouped bar chart
sns.set_style("whitegrid")
fig, ax = plt.subplots(figsize=(8, 5))

# Group by the four success rate categories
categories = ["0%", "33%", "67%", "100%"]
rates = [0.0, 1 / 3, 2 / 3, 1.0]

v1_counts = []
v2_counts = []
for rate in rates:
    v1_counts.append((abs(v1["success_rate"] - rate) < 0.01).sum())
    v2_counts.append((abs(v2["success_rate"] - rate) < 0.01).sum())

x = range(len(categories))
width = 0.35

bars1 = ax.bar([i - width / 2 for i in x], v1_counts, width, label="v1", alpha=0.7)
bars2 = ax.bar([i + width / 2 for i in x], v2_counts, width, label="v2", alpha=0.7)

# Add value labels on bars
for bars in [bars1, bars2]:
    for bar in bars:
        height = bar.get_height()
        if height > 0:
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                height,
                f"{int(height)}",
                ha="center",
                va="bottom",
                fontsize=9,
            )

ax.set_xlabel("Success Rate")
ax.set_ylabel("Number of Tasks")
ax.set_title("Distribution of Success Rates: v1 vs v2")
ax.set_xticks(x)
ax.set_xticklabels(categories)
ax.legend()
ax.grid(True, alpha=0.3, axis="y")
plt.tight_layout()
plt.savefig(output_dir / "success_rate_distribution.png", dpi=150)
print(f"\nSaved plot: {output_dir}/success_rate_distribution.png")

# Plot 2: Change histogram for common tasks
fig, ax = plt.subplots(figsize=(8, 5))
ax.hist(comparison["change"], bins=30, alpha=0.7, edgecolor="black")
ax.axvline(x=0, color="red", linestyle="--", linewidth=2, label="No change")
ax.set_xlabel("Success Rate Change (v2 - v1)")
ax.set_ylabel("Number of Tasks")
ax.set_title("Distribution of Performance Changes (v1 → v2)")
ax.legend()
ax.grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig(output_dir / "performance_changes.png", dpi=150)
print(f"Saved plot: {output_dir}/performance_changes.png")

# Plot 3: Bar chart showing improvement categories
fig, ax = plt.subplots(figsize=(8, 5))
categories = ["Improved\n(v2 > v1)", "Unchanged", "Degraded\n(v2 < v1)"]
counts = [len(improved), len(same), len(degraded)]
colors = ["green", "gray", "red"]
bars = ax.bar(categories, counts, color=colors, alpha=0.7, edgecolor="black")

# Add percentage labels on bars
for bar, count in zip(bars, counts):
    height = bar.get_height()
    ax.text(
        bar.get_x() + bar.get_width() / 2.0,
        height,
        f"{count}\n({count / len(comparison) * 100:.1f}%)",
        ha="center",
        va="bottom",
        fontsize=12,
        fontweight="bold",
    )

ax.set_ylabel("Number of Tasks")
ax.set_title("Performance Changes: v1 → v2")
ax.set_ylim(0, max(counts) * 1.15)
ax.grid(True, alpha=0.3, axis="y")
plt.tight_layout()
plt.savefig(output_dir / "improvement_categories.png", dpi=150)
print(f"Saved plot: {output_dir}/improvement_categories.png")


def plot_grader_performance(grader_comparison, v1_data, v2_data, level_name, filename):
    """Create grader performance plot."""
    fig, ax = plt.subplots(figsize=(10, 7))

    grader_sorted = grader_comparison.sort_values("v2_avg")
    x_pos = range(len(grader_sorted))
    width = 0.35

    # Plot v1 and v2 bars
    bars_v1 = ax.barh(
        [i - width / 2 for i in x_pos],
        grader_sorted["v1_avg"],
        width,
        label="v1",
        alpha=0.7,
        color="steelblue",
    )
    bars_v2 = ax.barh(
        [i + width / 2 for i in x_pos],
        grader_sorted["v2_avg"],
        width,
        label="v2",
        alpha=0.7,
        color="coral",
    )

    # Add task count labels
    for i, (_grader, row) in enumerate(grader_sorted.iterrows()):
        # v1 label
        if row["v1_count"] > 0:
            ax.text(
                row["v1_avg"] + 0.02,
                i - width / 2,
                f"n={int(row['v1_count'])}",
                va="center",
                fontsize=7,
                color="darkblue",
            )
        # v2 label
        if row["v2_count"] > 0:
            ax.text(
                row["v2_avg"] + 0.02,
                i + width / 2,
                f"n={int(row['v2_count'])}",
                va="center",
                fontsize=7,
                color="darkred",
            )

    ax.set_yticks(x_pos)
    ax.set_yticklabels(grader_sorted.index, fontsize=9)
    ax.set_xlabel("Average Success Rate")
    ax.set_ylabel("Grader")
    ax.set_title(f"{level_name} Grader Performance: v1 vs v2")
    ax.set_xlim(0, 1.15)
    ax.axvline(
        x=v1_data["success_rate"].mean(),
        color="steelblue",
        linestyle="--",
        linewidth=1.5,
        alpha=0.7,
        label=f"v1 overall: {v1_data['success_rate'].mean():.1%}",
    )
    ax.axvline(
        x=v2_data["success_rate"].mean(),
        color="coral",
        linestyle="--",
        linewidth=1.5,
        alpha=0.7,
        label=f"v2 overall: {v2_data['success_rate'].mean():.1%}",
    )
    ax.legend(loc="lower right")
    ax.grid(True, alpha=0.3, axis="x")
    plt.tight_layout()
    plt.savefig(output_dir / filename, dpi=150)
    print(f"Saved plot: {output_dir}/{filename}")


# Plot L1 grader performance
if l1_comparison is not None:
    plot_grader_performance(l1_comparison, v1, v2, "L1", "l1_grader_performance.png")

# Plot L2 grader performance
if l2_comparison is not None:
    plot_grader_performance(l2_comparison, v1, v2, "L2", "l2_grader_performance.png")
