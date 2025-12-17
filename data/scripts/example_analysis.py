"""
Example Analysis Script for Benchmark Data

This script demonstrates how to load and analyze the benchmark data.
Copy and modify this for your own analyses.

Usage:
    uv run python -m data.scripts.example_analysis
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path

# =============================================================================
# CONFIGURATION
# =============================================================================

DATA_DIR = Path(__file__).parent.parent / "benchmark_data" / "2025-12-09_to_2025-12-16"

# =============================================================================
# DATA LOADING
# =============================================================================


def load_runs():
    """Load benchmark runs data."""
    return pd.read_parquet(DATA_DIR / "benchmark_runs.parquet")


def load_task_scores():
    """Load task-level scores."""
    return pd.read_parquet(DATA_DIR / "task_scores.parquet")


def load_task_stats():
    """Load pre-computed task statistics."""
    return pd.read_csv(DATA_DIR / "task_statistics.csv", index_col=0)


def filter_v21_tasks(df):
    """Filter to only v21_ tasks."""
    return df[df["task_id"].str.startswith("v21_")].copy()


def remove_outliers_zscore(df, z_threshold=2):
    """Remove outliers per task using Z-score threshold."""

    def remove_task_outliers(group):
        scores = group["avg_programmatic_score"]
        mean, std = scores.mean(), scores.std()
        if std > 0:
            z_scores = np.abs((scores - mean) / std)
            return group[z_scores <= z_threshold]
        return group

    return df.groupby("task_id", group_keys=False).apply(remove_task_outliers)


# =============================================================================
# EXAMPLE 1: Basic Statistics
# =============================================================================


def example_basic_stats():
    """Show basic statistics for all tasks."""
    print("\n" + "=" * 60)
    print("EXAMPLE 1: Basic Statistics")
    print("=" * 60)

    scores = filter_v21_tasks(load_task_scores())
    scores = remove_outliers_zscore(scores)

    # Overall stats
    print(f"\nTotal records: {len(scores)}")
    print(f"Unique tasks: {scores['task_id'].nunique()}")
    print(f"Overall mean score: {scores['avg_programmatic_score'].mean():.2f}")
    print(f"Overall std: {scores['avg_programmatic_score'].std():.2f}")

    # Per-task stats
    task_stats = scores.groupby("task_id")["avg_programmatic_score"].agg(["mean", "std", "count"])
    task_stats = task_stats.sort_values("mean", ascending=False)

    print("\nTop 5 tasks by mean score:")
    print(task_stats.head().to_string())

    print("\nBottom 5 tasks by mean score:")
    print(task_stats.tail().to_string())


# =============================================================================
# EXAMPLE 2: Time Series Analysis
# =============================================================================


def example_time_series():
    """Analyze score trends over time."""
    print("\n" + "=" * 60)
    print("EXAMPLE 2: Time Series Analysis")
    print("=" * 60)

    scores = filter_v21_tasks(load_task_scores())
    scores = remove_outliers_zscore(scores)

    # Aggregate by day
    scores["date"] = scores["created_at"].dt.date
    daily = scores.groupby("date")["avg_programmatic_score"].agg(["mean", "std", "count"])

    print("\nDaily score summary:")
    print(daily.to_string())

    # Plot
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(daily.index, daily["mean"], "b-o", label="Daily Mean")
    ax.fill_between(
        daily.index, daily["mean"] - daily["std"], daily["mean"] + daily["std"], alpha=0.3
    )
    ax.set_xlabel("Date")
    ax.set_ylabel("Score")
    ax.set_title("Daily Benchmark Scores")
    ax.legend()
    ax.grid(alpha=0.3)
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(DATA_DIR / "plots" / "example_daily_trend.png", dpi=150)
    plt.close()
    print(f"\nSaved: {DATA_DIR / 'plots' / 'example_daily_trend.png'}")


# =============================================================================
# EXAMPLE 3: Task Comparison
# =============================================================================


def example_task_comparison():
    """Compare specific tasks side by side."""
    print("\n" + "=" * 60)
    print("EXAMPLE 3: Task Comparison")
    print("=" * 60)

    scores = filter_v21_tasks(load_task_scores())
    scores = remove_outliers_zscore(scores)

    # Select tasks to compare
    tasks_to_compare = [
        "v21_is_only_30_min_3_statements_model",  # High performer
        "v21_cre_waterfall",  # High variance
        "v21_privateco_turn9_creation",  # Low performer
    ]

    fig, axes = plt.subplots(1, 3, figsize=(14, 4))

    for ax, task_id in zip(axes, tasks_to_compare):
        task_scores = scores[scores["task_id"] == task_id]["avg_programmatic_score"]

        if len(task_scores) > 0:
            ax.hist(task_scores, bins=20, edgecolor="black", alpha=0.7)
            ax.axvline(
                task_scores.mean(),
                color="red",
                linestyle="--",
                label=f"Mean: {task_scores.mean():.2f}",
            )
            ax.set_xlabel("Score")
            ax.set_ylabel("Frequency")
            ax.set_title(task_id.replace("v21_", "")[:25])
            ax.legend()
            ax.set_xlim(0, 10)

    plt.tight_layout()
    plt.savefig(DATA_DIR / "plots" / "example_task_comparison.png", dpi=150)
    plt.close()
    print(f"Saved: {DATA_DIR / 'plots' / 'example_task_comparison.png'}")


# =============================================================================
# EXAMPLE 4: Score Distribution Heatmap
# =============================================================================


def example_heatmap():
    """Create a heatmap of task scores over time."""
    print("\n" + "=" * 60)
    print("EXAMPLE 4: Score Heatmap by Task and Day")
    print("=" * 60)

    scores = filter_v21_tasks(load_task_scores())
    scores = remove_outliers_zscore(scores)

    # Pivot: tasks x dates
    scores["date"] = scores["created_at"].dt.strftime("%m/%d")
    pivot = scores.pivot_table(
        values="avg_programmatic_score", index="task_id", columns="date", aggfunc="mean"
    )

    # Sort by overall mean
    pivot = pivot.loc[pivot.mean(axis=1).sort_values(ascending=False).index]

    # Shorten task names
    pivot.index = [t.replace("v21_", "")[:30] for t in pivot.index]

    # Plot
    fig, ax = plt.subplots(figsize=(12, 16))
    im = ax.imshow(pivot.values, aspect="auto", cmap="RdYlGn", vmin=0, vmax=10)

    ax.set_xticks(range(len(pivot.columns)))
    ax.set_xticklabels(pivot.columns, rotation=45, ha="right")
    ax.set_yticks(range(len(pivot.index)))
    ax.set_yticklabels(pivot.index, fontsize=7)

    plt.colorbar(im, label="Score")
    ax.set_xlabel("Date")
    ax.set_title("Task Score Heatmap (sorted by mean)")

    plt.tight_layout()
    plt.savefig(DATA_DIR / "plots" / "example_heatmap.png", dpi=150)
    plt.close()
    print(f"Saved: {DATA_DIR / 'plots' / 'example_heatmap.png'}")


# =============================================================================
# EXAMPLE 5: Variance Analysis
# =============================================================================


def example_variance_analysis():
    """Analyze which tasks have highest variance."""
    print("\n" + "=" * 60)
    print("EXAMPLE 5: Variance Analysis")
    print("=" * 60)

    scores = filter_v21_tasks(load_task_scores())
    scores = remove_outliers_zscore(scores)

    # Compute coefficient of variation (CV = std/mean)
    task_stats = scores.groupby("task_id")["avg_programmatic_score"].agg(["mean", "std", "count"])
    task_stats["cv"] = task_stats["std"] / task_stats["mean"] * 100  # As percentage
    task_stats = task_stats[task_stats["count"] >= 50]  # Min samples

    print("\nMost variable tasks (highest CV%):")
    print(task_stats.nlargest(10, "cv")[["mean", "std", "cv", "count"]].to_string())

    print("\nMost consistent tasks (lowest CV%):")
    consistent = task_stats[task_stats["mean"] > 1].nsmallest(10, "cv")  # Exclude near-zero means
    print(consistent[["mean", "std", "cv", "count"]].to_string())


# =============================================================================
# EXAMPLE 6: Run-Level Analysis
# =============================================================================


def example_run_analysis():
    """Analyze at the benchmark run level."""
    print("\n" + "=" * 60)
    print("EXAMPLE 6: Run-Level Analysis")
    print("=" * 60)

    runs = load_runs()

    print(f"\nTotal runs: {len(runs)}")
    print(f"\nStatus distribution:")
    print(runs["status"].value_counts().to_string())

    # Filter to completed runs
    completed = runs[runs["status"] == "completed"]
    print(f"\nCompleted runs: {len(completed)}")

    if "avg_programmatic_score" in completed.columns:
        print(f"Mean score across runs: {completed['avg_programmatic_score'].mean():.2f}")
        print(f"Std across runs: {completed['avg_programmatic_score'].std():.2f}")

    # Runs by agent server
    print("\nRuns by agent server:")
    print(runs["agent_server_url"].value_counts().head().to_string())


# =============================================================================
# EXAMPLE 7: Custom Filtering
# =============================================================================


def example_custom_filtering():
    """Example of custom data filtering."""
    print("\n" + "=" * 60)
    print("EXAMPLE 7: Custom Filtering")
    print("=" * 60)

    scores = filter_v21_tasks(load_task_scores())

    # Filter to specific date range
    start = pd.Timestamp("2025-12-10", tz="UTC")
    end = pd.Timestamp("2025-12-12", tz="UTC")
    filtered = scores[(scores["created_at"] >= start) & (scores["created_at"] <= end)]
    print(f"\nScores between {start.date()} and {end.date()}: {len(filtered)}")

    # Filter to specific tasks containing a keyword
    keyword = "valuation"
    matching = scores[scores["task_id"].str.contains(keyword, case=False)]
    print(f"\nTasks containing '{keyword}': {matching['task_id'].nunique()}")
    print(matching.groupby("task_id")["avg_programmatic_score"].mean().to_string())

    # Filter to high-performing tasks only
    task_means = scores.groupby("task_id")["avg_programmatic_score"].mean()
    high_performers = task_means[task_means > 8].index
    high_scores = scores[scores["task_id"].isin(high_performers)]
    print(f"\nHigh-performing tasks (mean > 8): {len(high_performers)}")


# =============================================================================
# EXAMPLE 8: Export to Different Formats
# =============================================================================


def example_export():
    """Export data to different formats."""
    print("\n" + "=" * 60)
    print("EXAMPLE 8: Export Examples")
    print("=" * 60)

    scores = filter_v21_tasks(load_task_scores())
    scores = remove_outliers_zscore(scores)

    # Compute summary
    summary = (
        scores.groupby("task_id")["avg_programmatic_score"]
        .agg(["count", "mean", "std", "min", "max"])
        .round(3)
    )

    # Export to CSV
    csv_path = DATA_DIR / "example_summary.csv"
    summary.to_csv(csv_path)
    print(f"Exported to CSV: {csv_path}")

    # Export to JSON
    json_path = DATA_DIR / "example_summary.json"
    summary.to_json(json_path, orient="index", indent=2)
    print(f"Exported to JSON: {json_path}")

    # Export pivot table
    scores["date"] = scores["created_at"].dt.strftime("%Y-%m-%d")
    pivot = scores.pivot_table(
        values="avg_programmatic_score", index="task_id", columns="date", aggfunc="mean"
    ).round(2)
    pivot_path = DATA_DIR / "example_pivot.csv"
    pivot.to_csv(pivot_path)
    print(f"Exported pivot to CSV: {pivot_path}")


# =============================================================================
# MAIN
# =============================================================================


def main():
    """Run all examples."""
    print("Benchmark Data Analysis Examples")
    print("=" * 60)
    print(f"Data directory: {DATA_DIR}")

    example_basic_stats()
    example_time_series()
    example_task_comparison()
    example_heatmap()
    example_variance_analysis()
    example_run_analysis()
    example_custom_filtering()
    example_export()

    print("\n" + "=" * 60)
    print("All examples completed!")
    print("=" * 60)


if __name__ == "__main__":
    main()
