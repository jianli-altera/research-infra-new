#!/usr/bin/env python3
"""Analyze SSB v1 tasks performance and comparison to v0."""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

# Paths
input_dir = Path("src/spreadsheetbench/ssb_v1/inputs")
output_dir = Path("src/spreadsheetbench/ssb_v1/outputs")
output_dir.mkdir(exist_ok=True)

v1_csv = input_dir / "ssb_v1.csv"
v0_csv = input_dir / "ssb_v0.csv"
assignments_csv = input_dir / "L2_assignment.csv"

# Load data
v1 = pd.read_csv(v1_csv)
v0 = pd.read_csv(v0_csv)
assignments = pd.read_csv(assignments_csv)

# Calculate success rates for v1 tasks
v1["success_rate"] = v1[["run_1", "run_2", "run_3"]].mean(axis=1)

# Filter v0 to only include v1 tasks for comparison
v0_filtered = v0[v0["task_id"].isin(v1["task_id"])].copy()
v0_filtered["success_rate"] = v0_filtered[["run_1", "run_2", "run_3", "run_4"]].mean(axis=1)

# Create assignments lookup (task_id -> rater email)
rater_map = dict(zip(assignments["Folder Name"], assignments["Uploaded By"]))
v1["rater"] = v1["task_id"].map(rater_map)

# Summary metrics
summary = []
summary.append("=" * 60)
summary.append("SSB v1 Success Rate Analysis")
summary.append("=" * 60)
summary.append(f"\nTotal tasks in v1: {len(v1)}")
summary.append(f"Tasks matched in v0: {len(v0_filtered)}")
summary.append(f"\nAverage success rate (v1): {v1['success_rate'].mean():.2%}")
summary.append(f"Median success rate (v1): {v1['success_rate'].median():.2%}")
summary.append("\nFor comparison:")
summary.append(f"Average success rate (v0): {v0_filtered['success_rate'].mean():.2%}")
summary.append(f"Median success rate (v0): {v0_filtered['success_rate'].median():.2%}")

# Distribution by success rate
summary.append("\n" + "-" * 60)
summary.append("Distribution by Success Rate (v1):")
summary.append("-" * 60)
for rate in [0.0, 1 / 3, 2 / 3, 1.0]:
    count = (abs(v1["success_rate"] - rate) < 0.01).sum()
    summary.append(f"{rate:.0%} success: {count:3d} tasks ({count / len(v1) * 100:5.1f}%)")

# Rater performance - fraction with >0% success
summary.append("\n" + "-" * 60)
summary.append("Rater Success Rates (v1 - Fraction >0%):")
summary.append("-" * 60)


# Calculate fraction of tasks with >0% success rate
def calc_success_fraction(group):
    return pd.Series({"fraction": (group > 0).sum() / len(group), "count": len(group)})


rater_stats_v1 = v1.groupby("rater")["success_rate"].apply(calc_success_fraction).unstack()
rater_stats_v1 = rater_stats_v1.sort_values("fraction", ascending=False)

for rater in rater_stats_v1.index:
    if pd.notna(rater):
        row = rater_stats_v1.loc[rater]
        summary.append(f"{rater:30s}: {row['fraction']:.2%} ({int(row['count'])} tasks)")

# Add v0 with rater info for comparison
v0_with_rater = v0_filtered.copy()
v0_with_rater["rater"] = v0_with_rater["task_id"].map(rater_map)
rater_stats_v0 = (
    v0_with_rater.groupby("rater")["success_rate"].apply(calc_success_fraction).unstack()
)


# Write summary
summary_text = "\n".join(summary)
(output_dir / "analysis_summary.txt").write_text(summary_text)
print(summary_text)

# Plot distribution comparison as scatter plot (unbinned)
sns.set_style("whitegrid")
fig, ax = plt.subplots(figsize=(5, 4))

# Count occurrences of each unique success rate
v1_counts = v1["success_rate"].value_counts().sort_index()
v0_counts = v0_filtered["success_rate"].value_counts().sort_index()

# Plot scatter points
ax.scatter(v1_counts.index, v1_counts.values, s=100, label="v1", alpha=0.7)
ax.scatter(v0_counts.index, v0_counts.values, s=100, label="v0", alpha=0.7, marker="s")

ax.set_xlabel("Success Rate")
ax.set_ylabel("Number of Tasks")
ax.set_title("Distribution of Success Rates: v0 vs v1")
ax.set_xlim(-0.05, 1.05)
ax.legend()
ax.grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig(output_dir / "success_rate_distribution.png", dpi=150)
print(f"\nSaved plot: {output_dir}/success_rate_distribution.png")

# Rater performance plot - compare v0 and v1
fig, ax = plt.subplots(figsize=(5, 8))

# Merge v0 and v1 stats
rater_comparison = pd.DataFrame(
    {
        "v1": rater_stats_v1["fraction"],
        "v0": rater_stats_v0["fraction"],
        "count": rater_stats_v1["count"],
    }
).sort_values("v1")

# Plot horizontal bars
y_pos = range(len(rater_comparison))
bar_height = 0.35

ax.barh(
    [y - bar_height / 2 for y in y_pos], rater_comparison["v0"], bar_height, label="v0", alpha=0.7
)
ax.barh(
    [y + bar_height / 2 for y in y_pos], rater_comparison["v1"], bar_height, label="v1", alpha=0.7
)

ax.set_yticks(y_pos)
# Add task count to y-axis labels
y_labels = [
    f"{rater} (n={int(rater_comparison.loc[rater, 'count'])})" for rater in rater_comparison.index
]
ax.set_yticklabels(y_labels, fontsize=7)
ax.set_xlabel("Fraction with >0% Success")
ax.set_ylabel("Rater")
ax.set_title("Success Rate by Rater: v0 vs v1 (Fraction >0%)")
ax.set_xlim(0, 1)
ax.legend()
plt.tight_layout()
plt.savefig(output_dir / "rater_performance.png", dpi=150)
print(f"Saved plot: {output_dir}/rater_performance.png")

# Task count by rater plot
fig, ax = plt.subplots(figsize=(5, 8))
task_counts = rater_stats_v1["count"].sort_values()
ax.barh(range(len(task_counts)), task_counts.values, alpha=0.7)
ax.set_yticks(range(len(task_counts)))
ax.set_yticklabels(task_counts.index, fontsize=8)
ax.set_xlabel("Number of Tasks")
ax.set_ylabel("Rater")
ax.set_title("Task Count by Rater")
plt.tight_layout()
plt.savefig(output_dir / "task_counts.png", dpi=150)
print(f"Saved plot: {output_dir}/task_counts.png")
