#!/usr/bin/env python3
"""Analyze SSB final benchmark scores."""

import pandas as pd
from pathlib import Path

# Read scores
scores_path = Path(__file__).parent / "scores.csv"
df = pd.read_csv(scores_path)

# Convert empty strings to NaN and then to numeric
df["run_1"] = pd.to_numeric(df["run_1"], errors="coerce")
df["run_2"] = pd.to_numeric(df["run_2"], errors="coerce")
df["run_3"] = pd.to_numeric(df["run_3"], errors="coerce")

# Calculate success rate per task (average across all runs)
df["task_success_rate"] = df[["run_1", "run_2", "run_3"]].mean(axis=1)

# Prepare output
output = []
output.append("=" * 60)
output.append("SSB FINAL BENCHMARK ANALYSIS")
output.append("=" * 60)

# Task distribution by success rate
output.append("\n" + "=" * 60)
output.append("TASK DISTRIBUTION BY SUCCESS RATE")
output.append("=" * 60)

# Define success rate brackets (non-overlapping, inclusive ranges)
brackets = [
    (0.0, 0.0, "0% (0/3 - failed all runs)"),
    (0.01, 0.50, "33% (1/3 - passed 1 run)"),
    (0.51, 0.99, "67% (2/3 - passed 2 runs)"),
    (1.0, 1.0, "100% (3/3 - passed all runs)"),
]

total_tasks_with_data = df["task_success_rate"].notna().sum()

for low, high, label in brackets:
    if low == high:
        count = ((df["task_success_rate"] == low) & df["task_success_rate"].notna()).sum()
    else:
        count = (
            (df["task_success_rate"] >= low)
            & (df["task_success_rate"] <= high)
            & df["task_success_rate"].notna()
        ).sum()

    pct = (count / total_tasks_with_data * 100) if total_tasks_with_data > 0 else 0
    output.append(f"{label:30s}: {count:4d} tasks ({pct:5.1f}%)")

output.append(f"\n{'Total tasks with data':30s}: {total_tasks_with_data:4d}")
output.append(f"{'Tasks with missing data':30s}: {df['task_success_rate'].isna().sum():4d}")
output.append(f"{'Total tasks':30s}: {len(df):4d}")

# Overall success rate
output.append("\n" + "=" * 60)
output.append("OVERALL SUCCESS RATE")
output.append("=" * 60)

all_runs = pd.concat([df["run_1"], df["run_2"], df["run_3"]])
total_runs = all_runs.notna().sum()
successful_runs = all_runs.sum()
overall_success_rate = (successful_runs / total_runs * 100) if total_runs > 0 else 0

output.append(f"Total runs executed: {total_runs}")
output.append(f"Successful runs: {int(successful_runs)}")
output.append(f"Failed runs: {int(total_runs - successful_runs)}")
output.append(f"\nOverall success rate: {overall_success_rate:.2f}%")

# Task-level statistics
output.append("\n" + "=" * 60)
output.append("TASK-LEVEL STATISTICS")
output.append("=" * 60)

task_stats = df["task_success_rate"].describe()
output.append(f"Mean success rate per task: {task_stats['mean']:.2%}")
output.append(f"Median success rate per task: {task_stats['50%']:.2%}")
output.append(f"Std deviation: {task_stats['std']:.2%}")
output.append(f"Min: {task_stats['min']:.2%}")
output.append(f"Max: {task_stats['max']:.2%}")

# Partial success analysis
output.append("\n" + "=" * 60)
output.append("PARTIAL SUCCESS ANALYSIS")
output.append("=" * 60)

partial_1_of_3 = df[df["task_success_rate"].between(0.01, 0.39)]
partial_2_of_3 = df[df["task_success_rate"].between(0.4, 0.8)]

output.append(f"\nTasks with 1/3 success rate: {len(partial_1_of_3)}")
if len(partial_1_of_3) > 0:
    output.append("Task IDs:")
    for _, row in partial_1_of_3.iterrows():
        runs = f"{int(row['run_1']) if pd.notna(row['run_1']) else '-'}/{int(row['run_2']) if pd.notna(row['run_2']) else '-'}/{int(row['run_3']) if pd.notna(row['run_3']) else '-'}"
        output.append(f"  {row['task_id']:15s} runs: {runs}")

output.append(f"\nTasks with 2/3 success rate: {len(partial_2_of_3)}")
if len(partial_2_of_3) > 0:
    output.append("Task IDs:")
    for _, row in partial_2_of_3.iterrows():
        runs = f"{int(row['run_1']) if pd.notna(row['run_1']) else '-'}/{int(row['run_2']) if pd.notna(row['run_2']) else '-'}/{int(row['run_3']) if pd.notna(row['run_3']) else '-'}"
        output.append(f"  {row['task_id']:15s} runs: {runs}")

# Consistency analysis
output.append("\n" + "=" * 60)
output.append("CONSISTENCY ANALYSIS")
output.append("=" * 60)

variable_tasks = df[(df["task_success_rate"] > 0) & (df["task_success_rate"] < 1)]
output.append(f"\nTasks with variable results (not all pass, not all fail): {len(variable_tasks)}")

if len(variable_tasks) > 0:
    output.append("\nBreakdown by success rate:")
    for rate in sorted(variable_tasks["task_success_rate"].unique()):
        count = (variable_tasks["task_success_rate"] == rate).sum()
        output.append(f"  {rate:.1%} success rate: {count} tasks")

# Write output to file
output_path = Path(__file__).parent / "analysis_results.txt"
with open(output_path, "w") as f:
    f.write("\n".join(output))

print(f"Analysis complete. Results written to: {output_path}")
print("\n".join(output))
