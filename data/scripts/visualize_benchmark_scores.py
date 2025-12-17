"""
Visualize benchmark scores for pv_release_v21 tasks.

Generates:
1. Box plot of score distributions per task
2. Task classification scatter (mean vs std)
3. Anomaly detection reference chart
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path

# =============================================================================
# CONFIGURATION - Modify this to match the data you want to visualize
# =============================================================================

# Data directory - should match the output from fetch_benchmark_scores.py
DATA_DIR = Path(__file__).parent.parent / "benchmark_data" / "2025-12-09_to_2025-12-16"

# Output directory for plots
PLOTS_DIR = DATA_DIR / "plots"
PLOTS_DIR.mkdir(parents=True, exist_ok=True)


def load_data(remove_outliers=True):
    """Load the benchmark data.

    Args:
        remove_outliers: If True, remove outliers with |Z-score| > 2 per task
    """
    task_scores_df = pd.read_parquet(DATA_DIR / "task_scores.parquet")
    # Filter to v21 tasks only
    v21_scores = task_scores_df[task_scores_df["task_id"].str.startswith("v21_")].copy()

    if remove_outliers:
        # Remove outliers per task using Z-score > 2
        original_count = len(v21_scores)

        def remove_task_outliers(group):
            scores = group["avg_programmatic_score"]
            mean, std = scores.mean(), scores.std()
            if std > 0:
                z_scores = np.abs((scores - mean) / std)
                return group[z_scores <= 2]
            return group

        v21_scores = v21_scores.groupby("task_id", group_keys=False).apply(remove_task_outliers)
        removed_count = original_count - len(v21_scores)
        print(
            f"Removed {removed_count} outliers ({100 * removed_count / original_count:.1f}%) with |Z| > 2"
        )

    return v21_scores


def compute_task_stats(df):
    """Compute statistics per task."""
    stats = df.groupby("task_id")["avg_programmatic_score"].agg(
        [
            "count",
            "mean",
            "std",
            "min",
            "max",
            lambda x: x.quantile(0.05),
            lambda x: x.quantile(0.25),
            lambda x: x.quantile(0.75),
            lambda x: x.quantile(0.95),
        ]
    )
    stats.columns = ["count", "mean", "std", "min", "max", "p5", "p25", "p75", "p95"]
    stats["range"] = stats["max"] - stats["min"]
    stats["iqr"] = stats["p75"] - stats["p25"]
    stats = stats.fillna(0)
    return stats


def plot_box_plot(df, stats):
    """Create box plot of score distributions per task."""
    # Sort tasks by mean score
    task_order = stats.sort_values("mean", ascending=True).index.tolist()

    # Prepare data for box plot
    fig, ax = plt.subplots(figsize=(14, 22))

    # Create box plot data
    box_data = [
        df[df["task_id"] == task]["avg_programmatic_score"].dropna().values for task in task_order
    ]

    # Shorten task names for display
    short_names = [t.replace("v21_", "").replace("_", " ")[:40] for t in task_order]

    bp = ax.boxplot(box_data, vert=False, patch_artist=True)

    # Color boxes by mean score
    means = [stats.loc[task, "mean"] for task in task_order]
    colors = plt.cm.RdYlGn([m / 10 for m in means])

    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.7)

    ax.set_yticklabels(short_names, fontsize=8)
    ax.set_xlabel("Score (0-10)", fontsize=12)
    ax.set_title(
        "Score Distribution by Task (sorted by mean)\nGreen=Good, Red=Bad", fontsize=14, pad=20
    )
    ax.axvline(x=5, color="gray", linestyle="--", alpha=0.5, label="Midpoint (5)")
    ax.set_xlim(-0.5, 10.5)
    ax.grid(axis="x", alpha=0.3)

    # Add more padding at bottom for x-axis label
    plt.subplots_adjust(bottom=0.08, top=0.95, left=0.25, right=0.95)
    plt.savefig(PLOTS_DIR / "task_score_boxplot.png", dpi=150)
    plt.close()
    print(f"Saved: {PLOTS_DIR / 'task_score_boxplot.png'}")


def plot_box_plot_with_stats(df, stats):
    """Create box plot with numeric stats (no outlier dots)."""
    # Sort tasks by mean score
    task_order = stats.sort_values("mean", ascending=True).index.tolist()

    # Prepare data for box plot
    fig, ax = plt.subplots(figsize=(16, 22))

    # Create box plot data
    box_data = [
        df[df["task_id"] == task]["avg_programmatic_score"].dropna().values for task in task_order
    ]

    # Shorten task names for display
    short_names = [t.replace("v21_", "").replace("_", " ")[:40] for t in task_order]

    # Box plot without outlier dots (sym='')
    bp = ax.boxplot(
        box_data,
        vert=False,
        patch_artist=True,
        sym="",
        whiskerprops=dict(linestyle="-", linewidth=1),
        medianprops=dict(color="black", linewidth=1.5),
    )

    # Color boxes by mean score
    means = [stats.loc[task, "mean"] for task in task_order]
    colors = plt.cm.RdYlGn([m / 10 for m in means])

    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.7)

    # Add numeric annotations for each task
    for i, task in enumerate(task_order):
        task_stats = stats.loc[task]
        mean_val = task_stats["mean"]
        p25_val = task_stats["p25"]
        p75_val = task_stats["p75"]

        y_pos = i + 1  # Box plot positions are 1-indexed

        # Add text: "mean (p25 - p75)"
        label = f"{mean_val:.1f} ({p25_val:.1f}-{p75_val:.1f})"
        # Position text to the right of the box
        ax.text(10.7, y_pos, label, va="center", ha="left", fontsize=7, fontfamily="monospace")

    ax.set_yticklabels(short_names, fontsize=8)
    ax.set_xlabel("Score (0-10)", fontsize=12)
    ax.set_title(
        "Score Distribution by Task (sorted by mean)\nNumbers show: Mean (P25-P75)",
        fontsize=14,
        pad=20,
    )
    ax.axvline(x=5, color="gray", linestyle="--", alpha=0.5, label="Midpoint (5)")
    ax.set_xlim(-0.5, 14)  # Extended to fit labels
    ax.grid(axis="x", alpha=0.3)

    # Add more padding
    plt.subplots_adjust(bottom=0.08, top=0.95, left=0.22, right=0.88)
    plt.savefig(PLOTS_DIR / "task_score_boxplot_stats.png", dpi=150)
    plt.close()
    print(f"Saved: {PLOTS_DIR / 'task_score_boxplot_stats.png'}")


def plot_classification_scatter(stats):
    """Create scatter plot: mean vs std (task classification)."""
    fig, ax = plt.subplots(figsize=(16, 11))

    # Filter to tasks with sufficient samples
    filtered = stats[stats["count"] >= 50].copy()

    # Create scatter
    scatter = ax.scatter(
        filtered["mean"],
        filtered["std"],
        c=filtered["mean"],
        cmap="RdYlGn",
        s=100,
        alpha=0.7,
        edgecolors="black",
        linewidth=0.5,
    )

    # Add quadrant lines
    mean_threshold = 5.0
    std_threshold = filtered["std"].median()

    ax.axvline(x=mean_threshold, color="gray", linestyle="--", alpha=0.5)
    ax.axhline(y=std_threshold, color="gray", linestyle="--", alpha=0.5)

    # Label quadrants
    ax.text(
        7.5, filtered["std"].max() * 0.95, "Good but\nVariable", fontsize=10, ha="center", alpha=0.7
    )
    ax.text(7.5, 0.3, "Consistently\nGood ✓", fontsize=10, ha="center", alpha=0.7, color="green")
    ax.text(
        2.5,
        filtered["std"].max() * 0.95,
        "Bad and\nVariable ✗",
        fontsize=10,
        ha="center",
        alpha=0.7,
        color="red",
    )
    ax.text(2.5, 0.3, "Consistently\nBad", fontsize=10, ha="center", alpha=0.7)

    # Label outlier points - adjust position based on location
    for idx, row in filtered.iterrows():
        if row["std"] > 2.5 or row["mean"] > 9.0 or row["mean"] < 1.5:
            short_name = idx.replace("v21_", "").replace("_", " ")[:30]
            # Position labels to the left for right-side points
            if row["mean"] > 7:
                ax.annotate(
                    short_name,
                    (row["mean"], row["std"]),
                    fontsize=7,
                    alpha=0.8,
                    xytext=(-5, 5),
                    textcoords="offset points",
                    ha="right",
                )
            else:
                ax.annotate(
                    short_name,
                    (row["mean"], row["std"]),
                    fontsize=7,
                    alpha=0.8,
                    xytext=(5, 5),
                    textcoords="offset points",
                    ha="left",
                )

    ax.set_xlabel("Mean Score", fontsize=12)
    ax.set_ylabel("Standard Deviation", fontsize=12)
    ax.set_title(
        "Task Classification: Mean Score vs Variability\n(66 tasks, min 50 samples each)",
        fontsize=14,
        pad=20,
    )
    ax.set_xlim(-0.5, 10.5)
    ax.set_ylim(-0.1, filtered["std"].max() * 1.15)
    ax.grid(alpha=0.3)

    plt.colorbar(scatter, label="Mean Score")
    plt.subplots_adjust(bottom=0.1, top=0.92, left=0.08, right=0.95)
    plt.savefig(PLOTS_DIR / "task_classification_scatter.png", dpi=150)
    plt.close()
    print(f"Saved: {PLOTS_DIR / 'task_classification_scatter.png'}")


def plot_anomaly_reference(stats):
    """Create anomaly detection reference chart."""
    # Sort by mean
    sorted_stats = stats.sort_values("mean", ascending=False).head(30)  # Top 30 for readability

    fig, ax = plt.subplots(figsize=(14, 11))

    tasks = sorted_stats.index.tolist()
    y_pos = np.arange(len(tasks))

    # Plot mean ± 2σ bands
    means = sorted_stats["mean"].values
    stds = sorted_stats["std"].values

    # 2-sigma bands (95% of data)
    lower_2s = np.maximum(0, means - 2 * stds)
    upper_2s = np.minimum(10, means + 2 * stds)

    # 1-sigma bands (68% of data)
    lower_1s = np.maximum(0, means - stds)
    upper_1s = np.minimum(10, means + stds)

    # Plot bands
    ax.barh(
        y_pos,
        upper_2s - lower_2s,
        left=lower_2s,
        height=0.8,
        color="lightblue",
        alpha=0.5,
        label="±2σ (95%)",
    )
    ax.barh(
        y_pos,
        upper_1s - lower_1s,
        left=lower_1s,
        height=0.8,
        color="steelblue",
        alpha=0.5,
        label="±1σ (68%)",
    )

    # Plot means
    ax.scatter(means, y_pos, color="darkblue", s=50, zorder=5, label="Mean")

    # Plot min/max as markers
    ax.scatter(
        sorted_stats["min"].values, y_pos, color="red", marker="|", s=100, zorder=5, label="Min"
    )
    ax.scatter(
        sorted_stats["max"].values, y_pos, color="green", marker="|", s=100, zorder=5, label="Max"
    )

    # Shorten names
    short_names = [t.replace("v21_", "").replace("_", " ")[:35] for t in tasks]
    ax.set_yticks(y_pos)
    ax.set_yticklabels(short_names, fontsize=9)

    ax.set_xlabel("Score (0-10)", fontsize=12)
    ax.set_title(
        "Anomaly Detection Reference: Score Ranges (Top 30 Tasks by Mean)\nBlue bands show normal range, Red/Green show observed min/max",
        fontsize=12,
        pad=20,
    )
    ax.set_xlim(-0.5, 10.5)
    ax.legend(loc="lower right")
    ax.grid(axis="x", alpha=0.3)

    plt.subplots_adjust(bottom=0.08, top=0.92, left=0.28, right=0.95)
    plt.savefig(PLOTS_DIR / "anomaly_reference_top30.png", dpi=150)
    plt.close()
    print(f"Saved: {PLOTS_DIR / 'anomaly_reference_top30.png'}")

    # Also save bottom 30
    sorted_stats_bottom = stats.sort_values("mean", ascending=True).head(30)

    fig, ax = plt.subplots(figsize=(14, 11))

    tasks = sorted_stats_bottom.index.tolist()
    y_pos = np.arange(len(tasks))

    means = sorted_stats_bottom["mean"].values
    stds = sorted_stats_bottom["std"].values

    lower_2s = np.maximum(0, means - 2 * stds)
    upper_2s = np.minimum(10, means + 2 * stds)
    lower_1s = np.maximum(0, means - stds)
    upper_1s = np.minimum(10, means + stds)

    ax.barh(
        y_pos,
        upper_2s - lower_2s,
        left=lower_2s,
        height=0.8,
        color="lightsalmon",
        alpha=0.5,
        label="±2σ (95%)",
    )
    ax.barh(
        y_pos,
        upper_1s - lower_1s,
        left=lower_1s,
        height=0.8,
        color="salmon",
        alpha=0.5,
        label="±1σ (68%)",
    )

    ax.scatter(means, y_pos, color="darkred", s=50, zorder=5, label="Mean")
    ax.scatter(
        sorted_stats_bottom["min"].values,
        y_pos,
        color="red",
        marker="|",
        s=100,
        zorder=5,
        label="Min",
    )
    ax.scatter(
        sorted_stats_bottom["max"].values,
        y_pos,
        color="green",
        marker="|",
        s=100,
        zorder=5,
        label="Max",
    )

    short_names = [t.replace("v21_", "").replace("_", " ")[:35] for t in tasks]
    ax.set_yticks(y_pos)
    ax.set_yticklabels(short_names, fontsize=9)

    ax.set_xlabel("Score (0-10)", fontsize=12)
    ax.set_title(
        "Anomaly Detection Reference: Score Ranges (Bottom 30 Tasks by Mean)\nBands show normal range, Red/Green show observed min/max",
        fontsize=12,
        pad=20,
    )
    ax.set_xlim(-0.5, 10.5)
    ax.legend(loc="lower right")
    ax.grid(axis="x", alpha=0.3)

    plt.subplots_adjust(bottom=0.08, top=0.92, left=0.28, right=0.95)
    plt.savefig(PLOTS_DIR / "anomaly_reference_bottom30.png", dpi=150)
    plt.close()
    print(f"Saved: {PLOTS_DIR / 'anomaly_reference_bottom30.png'}")


def plot_score_over_time(df):
    """Plot overall score trend over time."""
    # Aggregate by hour
    df_time = df.copy()
    df_time["hour"] = df_time["created_at"].dt.floor("h")

    hourly_stats = df_time.groupby("hour")["avg_programmatic_score"].agg(["mean", "std", "count"])

    fig, ax = plt.subplots(figsize=(14, 7))

    ax.plot(hourly_stats.index, hourly_stats["mean"], "b-", linewidth=1.5, label="Hourly Mean")
    ax.fill_between(
        hourly_stats.index,
        hourly_stats["mean"] - hourly_stats["std"],
        hourly_stats["mean"] + hourly_stats["std"],
        alpha=0.3,
        label="±1 Std Dev",
    )

    ax.set_xlabel("Time", fontsize=12)
    ax.set_ylabel("Average Score", fontsize=12)
    ax.set_title(
        "Overall Benchmark Score Over Time (7 days)\nHourly aggregation with ±1σ band",
        fontsize=14,
        pad=20,
    )
    ax.legend()
    ax.grid(alpha=0.3)
    ax.set_ylim(0, 10)

    plt.xticks(rotation=45, ha="right")
    plt.subplots_adjust(bottom=0.18, top=0.90, left=0.08, right=0.95)
    plt.savefig(PLOTS_DIR / "score_over_time.png", dpi=150)
    plt.close()
    print(f"Saved: {PLOTS_DIR / 'score_over_time.png'}")


def save_stats_csv(stats):
    """Save statistics to CSV for reference."""
    stats_export = stats.copy()
    stats_export = stats_export.round(3)
    stats_export.to_csv(DATA_DIR / "task_statistics.csv")
    print(f"Saved: {DATA_DIR / 'task_statistics.csv'}")


def main():
    print("Loading data...")
    df = load_data()
    print(f"Loaded {len(df)} score records for {df['task_id'].nunique()} tasks")

    print("\nComputing statistics...")
    stats = compute_task_stats(df)

    print("\nGenerating visualizations...")
    plot_box_plot(df, stats)
    plot_box_plot_with_stats(df, stats)
    plot_classification_scatter(stats)
    plot_anomaly_reference(stats)
    plot_score_over_time(df)
    save_stats_csv(stats)

    print(f"\nAll plots saved to: {PLOTS_DIR}")


if __name__ == "__main__":
    main()
