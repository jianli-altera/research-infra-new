#!/usr/bin/env python3
"""
Analyze success rate distribution from scores CSV.

Calculates the proportion of tasks at each success rate level.
Success rate = number of successful runs / total runs (excluding empty cells).
"""

import sys
from pathlib import Path

import pandas as pd


def analyze_success_rates(csv_path: str) -> None:
    """Analyze and display success rate distribution."""
    df = pd.read_csv(csv_path)

    # Get run columns (all columns except task_id)
    run_cols = [col for col in df.columns if col != "task_id"]

    # Calculate success rate for each task
    success_rates = []
    for _, row in df.iterrows():
        runs = row[run_cols]
        # Filter out empty values
        valid_runs = runs.dropna()

        if len(valid_runs) == 0:
            # Skip tasks with no valid runs
            continue

        success_rate = valid_runs.sum() / len(valid_runs)
        success_rates.append(success_rate)

    # Count tasks at each success rate
    success_rate_counts = pd.Series(success_rates).value_counts().sort_index()

    total_tasks = len(success_rates)

    print(f"Total tasks analyzed: {total_tasks}")
    print("\nSuccess Rate Distribution:")
    print("-" * 50)

    for rate, count in success_rate_counts.items():
        proportion = count / total_tasks
        percentage = proportion * 100
        bar = "█" * int(percentage / 2)  # Visual bar chart

        print(f"{rate:.2%}: {count:4d} tasks ({percentage:5.1f}%) {bar}")

    print("-" * 50)

    # Summary statistics
    avg_success_rate = sum(success_rates) / len(success_rates)
    print(f"\nAverage success rate: {avg_success_rate:.2%}")

    # Count tasks by success rate buckets
    perfect = sum(1 for r in success_rates if r == 1.0)
    high = sum(1 for r in success_rates if 0.66 <= r < 1.0)
    medium = sum(1 for r in success_rates if 0.33 <= r < 0.66)
    low = sum(1 for r in success_rates if 0 < r < 0.33)
    failed = sum(1 for r in success_rates if r == 0.0)

    print("\nBucketed Distribution:")
    print(f"  Perfect (100%):     {perfect:4d} ({perfect / total_tasks * 100:5.1f}%)")
    print(f"  High (66-99%):      {high:4d} ({high / total_tasks * 100:5.1f}%)")
    print(f"  Medium (33-65%):    {medium:4d} ({medium / total_tasks * 100:5.1f}%)")
    print(f"  Low (1-32%):        {low:4d} ({low / total_tasks * 100:5.1f}%)")
    print(f"  Failed (0%):        {failed:4d} ({failed / total_tasks * 100:5.1f}%)")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        csv_path = sys.argv[1]
    else:
        csv_path = "/Users/alteratest/Desktop/REPOS/shortcut-data-pipeline/data/generated/SSB_L1_20251103_235729/scores.csv"

    if not Path(csv_path).exists():
        print(f"Error: File not found: {csv_path}")
        sys.exit(1)

    analyze_success_rates(csv_path)
