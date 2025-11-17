#!/usr/bin/env python3
"""Compare verification results from two different benchmark runs.

Outputs CSV with raw scores and averages, plus scatter plot.

Usage:
    uv run -m scripts.analysis.compare_runs
"""

import json
import re
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


def extract_base_task_name(task_id: str) -> str:
    """Extract base task name by removing _run_X suffix."""
    return re.sub(r"_run_\d+$", "", task_id)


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
    # Paths - edit these to compare different runs
    base_dir = Path("data/verified_runs")
    run1_path = base_dir / "pv_staging_3x" / "verification_summary.json"
    run2_path = base_dir / "pv_multiagent_1x" / "verification_summary.json"

    # For backwards compatibility
    staging_path = run1_path
    multiagent_path = run2_path

    # Load data
    print("Loading staging results...")
    staging_df = load_and_process_staging(staging_path)

    print("Loading multiagent results...")
    multiagent_df = load_multiagent(multiagent_path)

    # Merge
    print("Merging datasets...")
    merged_df = staging_df.merge(multiagent_df, on="base_task", how="outer")

    # Sort by base task name
    merged_df = merged_df.sort_values("base_task")

    # Save CSV
    output_csv = base_dir / "run_comparison.csv"
    merged_df.to_csv(output_csv, index=False)
    print(f"Saved CSV to: {output_csv}")

    # Create scatter plot
    print("Creating scatter plot...")

    # Filter rows where both conditions have scores
    plot_df = merged_df.dropna(subset=["staging_avg", "multiagent_score"])

    fig, ax = plt.subplots(figsize=(10, 10))

    # Scatter plot
    ax.scatter(
        plot_df["staging_avg"],
        plot_df["multiagent_score"],
        alpha=0.6,
        s=50,
        edgecolors="black",
        linewidth=0.5,
    )

    # Add diagonal line (y=x) for reference
    ax.plot([0, 1], [0, 1], "r--", alpha=0.5, label="y=x (perfect agreement)")

    # Labels and title
    ax.set_xlabel("Staging (Average of 3 runs)", fontsize=12)
    ax.set_ylabel("Multiagent (Single run)", fontsize=12)
    ax.set_title("Staging vs Multiagent Task Scores", fontsize=14, fontweight="bold")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # Set equal aspect and limits
    ax.set_xlim(-0.05, 1.05)
    ax.set_ylim(-0.05, 1.05)
    ax.set_aspect("equal")

    # Add summary statistics
    stats_text = f"N tasks: {len(plot_df)}\n"
    stats_text += f"Staging mean: {plot_df['staging_avg'].mean():.3f}\n"
    stats_text += f"Multiagent mean: {plot_df['multiagent_score'].mean():.3f}\n"
    stats_text += f"Correlation: {plot_df['staging_avg'].corr(plot_df['multiagent_score']):.3f}"
    ax.text(
        0.02,
        0.98,
        stats_text,
        transform=ax.transAxes,
        fontsize=10,
        verticalalignment="top",
        bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.5),
    )

    plt.tight_layout()

    # Save plot
    output_plot = base_dir / "run_comparison_plot.png"
    plt.savefig(output_plot, dpi=300, bbox_inches="tight")
    print(f"Saved plot to: {output_plot}")

    # Print summary
    print("\n=== Summary Statistics ===")
    print(f"Total tasks compared: {len(plot_df)}")
    print(f"Staging average score: {plot_df['staging_avg'].mean():.4f}")
    print(f"Multiagent average score: {plot_df['multiagent_score'].mean():.4f}")
    print(f"Correlation: {plot_df['staging_avg'].corr(plot_df['multiagent_score']):.4f}")
    print(f"\nTasks only in staging: {len(merged_df[merged_df['multiagent_score'].isna()])}")
    print(f"Tasks only in multiagent: {len(merged_df[merged_df['staging_avg'].isna()])}")


if __name__ == "__main__":
    main()
