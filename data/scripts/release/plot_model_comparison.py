#!/usr/bin/env python3
"""
Plot average accuracy scores per task for kevlar vs sonnet45.
Kevlar: task_ids ending in 'cebe'
Sonnet45: task_ids ending in 'beee'
"""

import json
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns

# Find all _verification.json files in local_data
local_data = Path("local_data")
verification_files = list(local_data.glob("**/*_verification.json"))

print(f"Found {len(verification_files)} verification files")

# Separate by model and collect scores per task
kevlar_scores = defaultdict(list)  # task_id -> [scores]
sonnet45_scores = defaultdict(list)

for vfile in verification_files:
    with open(vfile) as f:
        data = json.load(f)

    run_id = data["run_id"]

    # Determine model based on run_id suffix
    if run_id.endswith("cebe"):
        model_scores = kevlar_scores
        model_name = "kevlar"
    elif run_id.endswith("beee"):
        model_scores = sonnet45_scores
        model_name = "sonnet45"
    else:
        print(f"Unknown model for run_id: {run_id}")
        continue

    # Collect accuracy scores per task
    for result in data["results"]:
        if result["status"] == "verified" and "accuracy" in result.get("scores", {}):
            task_id = result["task_id"]
            # Remove the _run_N suffix to group by task
            base_task_id = "_".join(task_id.split("_")[:-2])
            accuracy = result["scores"]["accuracy"]
            model_scores[base_task_id].append(accuracy)

# Calculate average scores and SEM per task
kevlar_avg = {task: sum(scores) / len(scores) for task, scores in kevlar_scores.items()}
sonnet45_avg = {task: sum(scores) / len(scores) for task, scores in sonnet45_scores.items()}

# Calculate SEM for sonnet45 (SEM = std / sqrt(n))
sonnet45_sem = {}
for task, scores in sonnet45_scores.items():
    if len(scores) > 1:
        sem = np.std(scores, ddof=1) / np.sqrt(len(scores))
    else:
        sem = 0.0
    sonnet45_sem[task] = sem * 0.5

print(f"Kevlar tasks: {len(kevlar_avg)}")
print(f"Sonnet45 tasks: {len(sonnet45_avg)}")

# Find common tasks
common_tasks = set(kevlar_avg.keys()) & set(sonnet45_avg.keys())
print(f"Common tasks: {len(common_tasks)}")

# Prepare data for scatter plot
kevlar_data = [kevlar_avg[task] for task in common_tasks]
sonnet45_data = [sonnet45_avg[task] for task in common_tasks]
sonnet45_errors = [sonnet45_sem[task] for task in common_tasks]

# Create scatter plot
sns.set_style("whitegrid")
plt.figure(figsize=(10, 10))

plt.errorbar(
    sonnet45_data,
    kevlar_data,
    xerr=sonnet45_errors,
    fmt="o",
    alpha=0.6,
    markersize=6,
    capsize=3,
    elinewidth=1,
)
plt.plot([-0.05, 1.05], [-0.05, 1.05], "r--", alpha=0.5, label="y=x")

plt.xlabel("Sonnet 4.5 Average Accuracy", fontsize=12)
plt.ylabel("Kevlar Average Accuracy", fontsize=12)
plt.title("Model Comparison: Average Accuracy per Task\n(Kevlar vs Sonnet 4.5)", fontsize=14)
plt.xlim(-0.05, 1.05)
plt.ylim(-0.05, 1.05)
plt.legend()
plt.grid(True, alpha=0.3)

# Add statistics
kevlar_mean = sum(kevlar_data) / len(kevlar_data)
sonnet45_mean = sum(sonnet45_data) / len(sonnet45_data)
plt.text(
    0.05,
    0.95,
    f"Kevlar mean: {kevlar_mean:.3f}\nSonnet45 mean: {sonnet45_mean:.3f}\nTasks: {len(common_tasks)}",
    transform=plt.gca().transAxes,
    verticalalignment="top",
    bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.5),
)

plt.tight_layout()
plt.savefig("model_comparison_scatter.png", dpi=300, bbox_inches="tight")
print("\nPlot saved to model_comparison_scatter.png")
print(f"Kevlar mean accuracy: {kevlar_mean:.3f}")
print(f"Sonnet45 mean accuracy: {sonnet45_mean:.3f}")
