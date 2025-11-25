#!/usr/bin/env python3
"""Analyze relationship between initial sheet count and score deltas.

Compares multiagent vs staging performance across tasks with different
initial sheet counts to determine if task complexity affects performance deltas.

Usage:
    uv run -m scripts.analysis.sheet_count_analysis
"""

import json
import re
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import openpyxl
import pandas as pd
import seaborn as sns


def extract_base_task_name(task_id: str) -> str:
    """Extract base task name by removing _run_X suffix."""
    return re.sub(r"_run_\d+$", "", task_id)


def get_initial_sheet_count(task_id: str, verified_runs_dir: Path) -> int | None:
    """Get sheet count from agent output file for a task.

    Uses the first run's agent output to determine initial sheet count,
    as the agent modifies the init file but doesn't change sheet structure.

    Args:
        task_id: Task ID with _run_X suffix
        verified_runs_dir: Directory containing downloaded run data

    Returns:
        Number of sheets, or None if file not found
    """
    # Find agent output file for this task
    task_dir = verified_runs_dir / task_id

    if not task_dir.exists():
        return None

    # Look for agent output file
    agent_output_files = list(task_dir.glob("agent_output_*.xlsx"))
    # Exclude ooxml files
    agent_output_files = [f for f in agent_output_files if "_ooxml" not in f.name]

    if not agent_output_files:
        return None

    try:
        wb = openpyxl.load_workbook(agent_output_files[0], read_only=True, data_only=True)
        sheet_count = len(wb.sheetnames)
        wb.close()
        return sheet_count
    except Exception as e:
        print(f"Warning: Could not read {agent_output_files[0]}: {e}")
        return None


def load_and_process_staging(staging_path: Path) -> pd.DataFrame:
    """Load staging results and compute averages across 3 runs."""
    with open(staging_path) as f:
        data = json.load(f)

    records = []
    for result in data["results"]:
        if result["status"] == "verified" and result.get("score") is not None:
            base_task = extract_base_task_name(result["task_id"])
            run_num = int(result["task_id"].split("_run_")[-1])
            records.append({"base_task": base_task, "run": run_num, "score": result["score"]})

    df = pd.DataFrame(records)

    # Pivot to get runs as columns
    pivot = df.pivot(index="base_task", columns="run", values="score")
    pivot.columns = [f"staging_run_{i}" for i in pivot.columns]

    # Compute average
    pivot["staging_avg"] = pivot.mean(axis=1)

    return pivot.reset_index()


def load_multiagent(multiagent_path: Path) -> pd.DataFrame:
    """Load multiagent results (single run)."""
    with open(multiagent_path) as f:
        data = json.load(f)

    records = []
    for result in data["results"]:
        if result["status"] == "verified" and result.get("score") is not None:
            base_task = extract_base_task_name(result["task_id"])
            records.append({"base_task": base_task, "multiagent_score": result["score"]})

    return pd.DataFrame(records)


def main():
    # Paths
    base_dir = Path("data/verified_runs")
    staging_dir = base_dir / "pv_staging_3x"
    multiagent_dir = base_dir / "pv_multiagent_1x"

    staging_path = staging_dir / "verification_summary.json"
    multiagent_path = multiagent_dir / "verification_summary.json"

    # Load verification data
    print("Loading staging results...")
    staging_df = load_and_process_staging(staging_path)

    print("Loading multiagent results...")
    multiagent_df = load_multiagent(multiagent_path)

    # Merge
    print("Merging datasets...")
    merged_df = staging_df.merge(multiagent_df, on="base_task", how="inner")

    # Calculate delta
    merged_df["score_delta"] = merged_df["multiagent_score"] - merged_df["staging_avg"]

    # Extract sheet counts
    # We'll use staging run_1 to get sheet count (could use any run or multiagent)
    print("Extracting sheet counts from agent output files...")
    sheet_counts = []
    for task_id in merged_df["base_task"]:
        # Try staging_run_1 first
        task_id_with_run = f"{task_id}_run_1"
        count = get_initial_sheet_count(task_id_with_run, staging_dir)

        # If not found in staging, try multiagent
        if count is None:
            count = get_initial_sheet_count(task_id, multiagent_dir)

        sheet_counts.append(count)

    merged_df["sheet_count"] = sheet_counts

    # Filter out tasks where we couldn't get sheet count
    missing_count = merged_df["sheet_count"].isna().sum()
    if missing_count > 0:
        print(f"Warning: Could not extract sheet counts for {missing_count} tasks")

    analysis_df = merged_df.dropna(subset=["sheet_count"]).copy()
    analysis_df["sheet_count"] = analysis_df["sheet_count"].astype(int)

    # Save detailed data
    output_csv = base_dir / "sheet_count_analysis.csv"
    analysis_df.to_csv(output_csv, index=False)
    print(f"Saved detailed data to: {output_csv}")

    # Compute summary statistics
    print("\n=== Summary Statistics ===")
    print(f"Total tasks analyzed: {len(analysis_df)}")
    print(f"\nSheet count distribution:")
    print(analysis_df["sheet_count"].value_counts().sort_index())

    print(
        f"\nOverall correlation (sheet_count vs score_delta): {analysis_df['sheet_count'].corr(analysis_df['score_delta']):.4f}"
    )

    print("\n=== Mean Delta by Sheet Count ===")
    grouped = (
        analysis_df.groupby("sheet_count")
        .agg(
            {
                "score_delta": ["count", "mean", "std"],
                "staging_avg": "mean",
                "multiagent_score": "mean",
            }
        )
        .round(4)
    )
    print(grouped)

    # Calculate % where multiagent > staging
    print("\n=== % Tasks Where Multiagent > Staging ===")
    for sheet_count in sorted(analysis_df["sheet_count"].unique()):
        subset = analysis_df[analysis_df["sheet_count"] == sheet_count]
        pct_better = (subset["multiagent_score"] > subset["staging_avg"]).mean() * 100
        print(f"{sheet_count} sheets: {pct_better:.1f}% ({len(subset)} tasks)")

    # Create visualizations
    print("\nGenerating visualizations...")

    # Set style
    sns.set_style("whitegrid")
    fig = plt.figure(figsize=(16, 12))

    # 1. Scatter plot: sheet count vs score delta
    ax1 = plt.subplot(2, 2, 1)
    scatter = ax1.scatter(
        analysis_df["sheet_count"],
        analysis_df["score_delta"],
        alpha=0.5,
        s=50,
        edgecolors="black",
        linewidth=0.5,
    )
    ax1.axhline(y=0, color="r", linestyle="--", alpha=0.5, label="No delta (y=0)")
    ax1.set_xlabel("Initial Sheet Count", fontsize=11)
    ax1.set_ylabel("Score Delta (Multiagent - Staging)", fontsize=11)
    ax1.set_title("Sheet Count vs Score Delta", fontsize=12, fontweight="bold")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # Add correlation text
    corr = analysis_df["sheet_count"].corr(analysis_df["score_delta"])
    ax1.text(
        0.02,
        0.98,
        f"Correlation: {corr:.3f}\nN = {len(analysis_df)}",
        transform=ax1.transAxes,
        fontsize=10,
        verticalalignment="top",
        bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.5),
    )

    # 2. Box plot: delta distribution by sheet count
    ax2 = plt.subplot(2, 2, 2)
    sheet_counts_sorted = sorted(analysis_df["sheet_count"].unique())
    box_data = [
        analysis_df[analysis_df["sheet_count"] == sc]["score_delta"].values
        for sc in sheet_counts_sorted
    ]

    bp = ax2.boxplot(box_data, tick_labels=sheet_counts_sorted, patch_artist=True)
    for patch in bp["boxes"]:
        patch.set_facecolor("lightblue")

    ax2.axhline(y=0, color="r", linestyle="--", alpha=0.5, label="No delta")
    ax2.set_xlabel("Initial Sheet Count", fontsize=11)
    ax2.set_ylabel("Score Delta (Multiagent - Staging)", fontsize=11)
    ax2.set_title("Delta Distribution by Sheet Count", fontsize=12, fontweight="bold")
    ax2.legend()
    ax2.grid(True, alpha=0.3, axis="y")

    # 3. Bar chart: mean delta by sheet count
    ax3 = plt.subplot(2, 2, 3)
    grouped_stats = analysis_df.groupby("sheet_count").agg(
        {"score_delta": ["mean", "std", "count"]}
    )

    x_pos = grouped_stats.index
    means = grouped_stats[("score_delta", "mean")]
    stds = grouped_stats[("score_delta", "std")]
    counts = grouped_stats[("score_delta", "count")]

    bars = ax3.bar(x_pos, means, yerr=stds, capsize=5, alpha=0.7, edgecolor="black", linewidth=1)

    # Color bars by positive/negative
    for i, (bar, mean_val) in enumerate(zip(bars, means)):
        if mean_val > 0:
            bar.set_color("green")
            bar.set_alpha(0.6)
        else:
            bar.set_color("red")
            bar.set_alpha(0.6)

    ax3.axhline(y=0, color="black", linestyle="-", linewidth=0.8)
    ax3.set_xlabel("Initial Sheet Count", fontsize=11)
    ax3.set_ylabel("Mean Score Delta (Multiagent - Staging)", fontsize=11)
    ax3.set_title("Mean Delta by Sheet Count (± 1 SD)", fontsize=12, fontweight="bold")
    ax3.set_xticks(x_pos)
    ax3.grid(True, alpha=0.3, axis="y")

    # Add sample sizes on bars
    for x, count, mean_val in zip(x_pos, counts, means):
        y_pos = mean_val + (0.02 if mean_val > 0 else -0.02)
        ax3.text(
            x, y_pos, f"n={count}", ha="center", va="bottom" if mean_val > 0 else "top", fontsize=9
        )

    # 4. Table: Detailed breakdown
    ax4 = plt.subplot(2, 2, 4)
    ax4.axis("tight")
    ax4.axis("off")

    table_data = []
    for sheet_count in sorted(analysis_df["sheet_count"].unique()):
        subset = analysis_df[analysis_df["sheet_count"] == sheet_count]
        n_tasks = len(subset)
        mean_staging = subset["staging_avg"].mean()
        mean_multiagent = subset["multiagent_score"].mean()
        mean_delta = subset["score_delta"].mean()
        pct_better = (subset["multiagent_score"] > subset["staging_avg"]).mean() * 100

        table_data.append(
            [
                sheet_count,
                n_tasks,
                f"{mean_staging:.3f}",
                f"{mean_multiagent:.3f}",
                f"{mean_delta:.3f}",
                f"{pct_better:.1f}%",
            ]
        )

    table = ax4.table(
        cellText=table_data,
        colLabels=["Sheets", "N", "Staging\nAvg", "Multi\nAgent", "Delta", "% MA>St"],
        cellLoc="center",
        loc="center",
        bbox=[0, 0, 1, 1],
    )
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1, 2)

    # Style header
    for i in range(6):
        table[(0, i)].set_facecolor("#4CAF50")
        table[(0, i)].set_text_props(weight="bold", color="white")

    # Alternate row colors
    for i in range(1, len(table_data) + 1):
        for j in range(6):
            if i % 2 == 0:
                table[(i, j)].set_facecolor("#f0f0f0")

    ax4.set_title(
        "Summary Table: Performance by Sheet Count", fontsize=12, fontweight="bold", pad=20
    )

    plt.tight_layout()

    # Save plot
    output_plot = base_dir / "sheet_count_analysis.png"
    plt.savefig(output_plot, dpi=300, bbox_inches="tight")
    print(f"Saved visualization to: {output_plot}")

    print("\n✓ Analysis complete!")


if __name__ == "__main__":
    main()
