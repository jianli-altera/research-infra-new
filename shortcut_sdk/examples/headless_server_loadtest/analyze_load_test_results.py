#!/usr/bin/env python3
"""
Analyze load test results and generate performance insights.

This script reads multiple load test result files and analyzes the relationship
between concurrent load (number of sessions) and performance metrics like
average response time, throughput, and success rates.

Usage:
    python3 analyze_load_test_results.py --input-dir load_test_results
    python3 analyze_load_test_results.py --input-dir load_test_results --output analysis.json
"""

import argparse
import json
from pathlib import Path
from typing import Any


def analyze_results(results_dir: Path) -> dict[str, Any]:
    """
    Analyze all load test results in a directory.

    Args:
        results_dir: Directory containing result JSON files

    Returns:
        Dictionary with analysis results
    """
    # Collect all result files
    result_files = sorted(results_dir.glob("results_*_sessions.json"))

    if not result_files:
        raise ValueError(f"No result files found in {results_dir}")

    print(f"Found {len(result_files)} result files")

    # Parse and aggregate results
    data_points = []

    for result_file in result_files:
        with open(result_file, "r") as f:
            result = json.load(f)

        # Extract key metrics
        concurrent_sessions = result["concurrent_sessions"]
        test_duration = result["test_duration_seconds"]
        successful_sessions = result["successful_sessions"]
        total_sessions = result["total_sessions"]
        successful_traces = result["successful_traces"]
        failed_traces = result["failed_traces"]
        total_traces = result["total_traces"]

        stats = result["statistics"]
        avg_session_duration = stats["avg_session_duration_ms"]
        min_session_duration = stats["min_session_duration_ms"]
        max_session_duration = stats["max_session_duration_ms"]
        traces_per_second = stats["traces_per_second"]

        # Calculate success rate
        session_success_rate = (
            (successful_sessions / total_sessions * 100) if total_sessions > 0 else 0
        )
        trace_success_rate = (successful_traces / total_traces * 100) if total_traces > 0 else 0

        # Server distribution
        server_count = len(result.get("server_distribution", {}))

        data_points.append(
            {
                "concurrent_sessions": concurrent_sessions,
                "test_duration_seconds": test_duration,
                "successful_sessions": successful_sessions,
                "failed_sessions": result["failed_sessions"],
                "session_success_rate": round(session_success_rate, 2),
                "successful_traces": successful_traces,
                "failed_traces": failed_traces,
                "trace_success_rate": round(trace_success_rate, 2),
                "avg_session_duration_ms": avg_session_duration,
                "min_session_duration_ms": min_session_duration,
                "max_session_duration_ms": max_session_duration,
                "traces_per_second": traces_per_second,
                "server_count": server_count,
            }
        )

    # Sort by concurrent sessions
    data_points.sort(key=lambda x: x["concurrent_sessions"])

    # Calculate insights
    insights = generate_insights(data_points)

    return {
        "summary": {
            "total_tests": len(data_points),
            "min_concurrency": data_points[0]["concurrent_sessions"],
            "max_concurrency": data_points[-1]["concurrent_sessions"],
        },
        "data_points": data_points,
        "insights": insights,
    }


def generate_insights(data_points: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate insights from the data points."""

    # Find optimal performance point (best throughput with good success rate)
    high_throughput_points = sorted(
        [p for p in data_points if p["trace_success_rate"] >= 95],
        key=lambda x: x["traces_per_second"],
        reverse=True,
    )

    optimal_point = high_throughput_points[0] if high_throughput_points else None

    # Find degradation point (where avg duration starts increasing significantly)
    degradation_point = None
    if len(data_points) > 1:
        baseline_duration = data_points[0]["avg_session_duration_ms"]
        for i, point in enumerate(data_points):
            if point["avg_session_duration_ms"] > baseline_duration * 1.5:
                degradation_point = point
                break

    # Calculate average metrics
    avg_success_rate = sum(p["trace_success_rate"] for p in data_points) / len(data_points)
    max_throughput = max(p["traces_per_second"] for p in data_points)

    # Find failure threshold
    first_failure = next(
        (p for p in data_points if p["failed_sessions"] > 0 or p["failed_traces"] > 0),
        None,
    )

    return {
        "optimal_concurrency": (optimal_point["concurrent_sessions"] if optimal_point else None),
        "optimal_throughput": (optimal_point["traces_per_second"] if optimal_point else None),
        "degradation_starts_at": (
            degradation_point["concurrent_sessions"] if degradation_point else None
        ),
        "max_observed_throughput": round(max_throughput, 2),
        "average_success_rate": round(avg_success_rate, 2),
        "first_failure_at_concurrency": (
            first_failure["concurrent_sessions"] if first_failure else None
        ),
    }


def print_report(analysis: dict[str, Any]):
    """Print a formatted report of the analysis."""
    print("\n" + "=" * 70)
    print("LOAD TEST ANALYSIS REPORT")
    print("=" * 70)

    summary = analysis["summary"]
    print(f"\nTotal tests:       {summary['total_tests']}")
    print(
        f"Concurrency range: {summary['min_concurrency']} - {summary['max_concurrency']} sessions"
    )

    insights = analysis["insights"]
    print("\n" + "=" * 70)
    print("KEY INSIGHTS")
    print("=" * 70)

    if insights["optimal_concurrency"]:
        print(f"\n✓ Optimal concurrency: {insights['optimal_concurrency']} sessions")
        print(f"  Throughput at optimal: {insights['optimal_throughput']} traces/sec")

    if insights["degradation_starts_at"]:
        print(
            f"\n⚠ Performance degradation starts at: {insights['degradation_starts_at']} sessions"
        )

    print(f"\n📊 Max observed throughput: {insights['max_observed_throughput']} traces/sec")
    print(f"✓ Average success rate: {insights['average_success_rate']}%")

    if insights["first_failure_at_concurrency"]:
        print(f"✗ First failure at: {insights['first_failure_at_concurrency']} concurrent sessions")
    else:
        print("✓ No failures observed across all tests")

    print("\n" + "=" * 70)
    print("DETAILED METRICS BY CONCURRENCY")
    print("=" * 70)
    print(
        f"\n{'Sessions':>8} {'Avg Duration':>13} {'Min':>8} {'Max':>8} {'Throughput':>11} {'Success':>8}"
    )
    print(f"{'':>8} {'(ms)':>13} {'(ms)':>8} {'(ms)':>8} {'(tr/s)':>11} {'Rate':>8}")
    print("-" * 70)

    for point in analysis["data_points"]:
        print(
            f"{point['concurrent_sessions']:>8} "
            f"{point['avg_session_duration_ms']:>13.2f} "
            f"{point['min_session_duration_ms']:>8} "
            f"{point['max_session_duration_ms']:>8} "
            f"{point['traces_per_second']:>11.2f} "
            f"{point['trace_success_rate']:>7.1f}%"
        )

    # Highlight interesting points
    print("\n" + "=" * 70)
    print("PERFORMANCE TRENDS")
    print("=" * 70)

    data_points = analysis["data_points"]

    # Calculate percentage increase from baseline
    if len(data_points) > 1:
        baseline = data_points[0]
        endpoint = data_points[-1]

        duration_increase = (
            (endpoint["avg_session_duration_ms"] - baseline["avg_session_duration_ms"])
            / baseline["avg_session_duration_ms"]
            * 100
        )
        throughput_change = (
            (endpoint["traces_per_second"] - baseline["traces_per_second"])
            / baseline["traces_per_second"]
            * 100
        )

        print(
            f"\nFrom {baseline['concurrent_sessions']} to {endpoint['concurrent_sessions']} sessions:"
        )
        print(f"  Avg duration: {duration_increase:+.1f}% change")
        print(f"  Throughput: {throughput_change:+.1f}% change")

        # Check for server scaling
        if baseline["server_count"] != endpoint["server_count"]:
            print(f"  Servers: {baseline['server_count']} → {endpoint['server_count']} (scaled up)")
        else:
            print(f"  Servers: {baseline['server_count']} (no scaling)")


def export_csv(analysis: dict[str, Any], output_path: Path):
    """Export data points to CSV for further analysis."""
    import csv

    csv_path = output_path.with_suffix(".csv")

    with open(csv_path, "w", newline="") as f:
        fieldnames = [
            "concurrent_sessions",
            "test_duration_seconds",
            "successful_sessions",
            "failed_sessions",
            "session_success_rate",
            "successful_traces",
            "failed_traces",
            "trace_success_rate",
            "avg_session_duration_ms",
            "min_session_duration_ms",
            "max_session_duration_ms",
            "traces_per_second",
            "server_count",
        ]

        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(analysis["data_points"])

    print(f"\n✓ Exported data to CSV: {csv_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Analyze load test results and generate performance insights",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--input-dir",
        required=True,
        help="Directory containing load test result JSON files",
    )
    parser.add_argument(
        "--output",
        help="Optional output file to save analysis as JSON",
    )
    parser.add_argument(
        "--export-csv",
        action="store_true",
        help="Export data points to CSV for further analysis",
    )

    args = parser.parse_args()

    # Run analysis
    results_dir = Path(args.input_dir)
    if not results_dir.exists():
        print(f"Error: Directory {results_dir} does not exist")
        return 1

    print(f"Analyzing results from {results_dir}...")
    analysis = analyze_results(results_dir)

    # Print report
    print_report(analysis)

    # Save JSON output if requested
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w") as f:
            json.dump(analysis, f, indent=2)

        print(f"\n✓ Saved analysis to {output_path}")

        # Export CSV if requested
        if args.export_csv:
            export_csv(analysis, output_path)


if __name__ == "__main__":
    main()
