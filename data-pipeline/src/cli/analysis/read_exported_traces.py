#!/usr/bin/env python3
"""
Utility functions to read and query exported LangSmith traces from S3.

This module provides helper functions to read Parquet files exported by
export_benchmark_traces.py from S3 and convert them to pandas DataFrames
for analysis.

Requirements:
    pip install pandas pyarrow s3fs

Usage:
    from read_exported_traces import load_benchmark_traces, query_traces

    # Load all traces for a benchmark
    df = load_benchmark_traces("benchmark_20251123_060004_fd128b73")

    # Query specific runs
    errors = query_traces(df, status="error")
    slow_runs = query_traces(df, min_duration_ms=5000)
"""

import os
from datetime import datetime
from typing import Dict, List, Optional, Union

import pandas as pd


def load_benchmark_traces(
    benchmark_id: str,
    bucket: str = "shortcut-trace-staging",
    region: str = "us-west-1",
    export_id: Optional[str] = None,
) -> pd.DataFrame:
    """
    Load all traces for a benchmark from S3 into a pandas DataFrame.

    Args:
        benchmark_id: Benchmark ID (e.g., "benchmark_20251123_060004_fd128b73")
        bucket: S3 bucket name
        region: AWS region
        export_id: Optional specific export ID (if None, loads latest)

    Returns:
        DataFrame with all trace runs

    Example:
        df = load_benchmark_traces("benchmark_20251123_060004_fd128b73")
        print(f"Loaded {len(df)} runs")
    """
    import s3fs

    # Initialize S3 filesystem
    s3 = s3fs.S3FileSystem(anon=False, client_kwargs={"region_name": region})

    # Build S3 path
    if export_id:
        s3_path = (
            f"{bucket}/benchmarks/{benchmark_id}/export_id={export_id}/**/*.parquet"
        )
    else:
        s3_path = f"{bucket}/benchmarks/{benchmark_id}/**/*.parquet"

    print(f"Loading traces from s3://{s3_path}")

    # Read all Parquet files
    df = pd.read_parquet(f"s3://{s3_path}", filesystem=s3)

    # Add derived columns for convenience
    if "start_time" in df.columns and "end_time" in df.columns:
        df["duration_ms"] = (
            pd.to_datetime(df["end_time"]) - pd.to_datetime(df["start_time"])
        ).dt.total_seconds() * 1000

    print(f"✅ Loaded {len(df)} runs from {len(df['trace_id'].nunique())} traces")

    return df


def load_trace_by_id(
    trace_id: str,
    benchmark_id: str,
    bucket: str = "shortcut-trace-staging",
    region: str = "us-west-1",
) -> pd.DataFrame:
    """
    Load all runs for a specific trace ID.

    Args:
        trace_id: Trace ID to load
        benchmark_id: Benchmark ID
        bucket: S3 bucket name
        region: AWS region

    Returns:
        DataFrame with all runs for the trace

    Example:
        trace = load_trace_by_id("abc123", "benchmark_20251123_060004_fd128b73")
        print(trace[["name", "run_type", "status", "duration_ms"]])
    """
    df = load_benchmark_traces(benchmark_id, bucket, region)
    trace_df = df[df["trace_id"] == trace_id].copy()

    # Sort by start_time for chronological order
    if "start_time" in trace_df.columns:
        trace_df = trace_df.sort_values("start_time")

    return trace_df


def query_traces(
    df: pd.DataFrame,
    status: Optional[str] = None,
    run_type: Optional[str] = None,
    min_duration_ms: Optional[float] = None,
    max_duration_ms: Optional[float] = None,
    has_error: Optional[bool] = None,
    name_contains: Optional[str] = None,
) -> pd.DataFrame:
    """
    Query traces with various filters.

    Args:
        df: DataFrame to filter
        status: Filter by status (e.g., "success", "error")
        run_type: Filter by run type (e.g., "chain", "llm", "tool")
        min_duration_ms: Minimum duration in milliseconds
        max_duration_ms: Maximum duration in milliseconds
        has_error: Filter runs with/without errors
        name_contains: Filter runs where name contains string

    Returns:
        Filtered DataFrame

    Example:
        # Find all errors
        errors = query_traces(df, status="error")

        # Find slow LLM calls
        slow_llm = query_traces(df, run_type="llm", min_duration_ms=5000)

        # Find specific runs
        agent_runs = query_traces(df, name_contains="Agent")
    """
    result = df.copy()

    if status is not None:
        result = result[result["status"] == status]

    if run_type is not None:
        result = result[result["run_type"] == run_type]

    if min_duration_ms is not None and "duration_ms" in result.columns:
        result = result[result["duration_ms"] >= min_duration_ms]

    if max_duration_ms is not None and "duration_ms" in result.columns:
        result = result[result["duration_ms"] <= max_duration_ms]

    if has_error is not None:
        if has_error:
            result = result[result["error"].notna()]
        else:
            result = result[result["error"].isna()]

    if name_contains is not None:
        result = result[result["name"].str.contains(name_contains, na=False)]

    return result


def get_trace_summary(df: pd.DataFrame) -> Dict:
    """
    Get summary statistics for a set of traces.

    Args:
        df: DataFrame with trace data

    Returns:
        Dictionary with summary statistics

    Example:
        summary = get_trace_summary(df)
        print(f"Total runs: {summary['total_runs']}")
        print(f"Unique traces: {summary['unique_traces']}")
        print(f"Error rate: {summary['error_rate']:.2%}")
    """
    summary = {
        "total_runs": len(df),
        "unique_traces": df["trace_id"].nunique() if "trace_id" in df.columns else 0,
    }

    # Status breakdown
    if "status" in df.columns:
        summary["status_counts"] = df["status"].value_counts().to_dict()
        total = len(df)
        summary["error_rate"] = (
            df["status"].eq("error").sum() / total if total > 0 else 0
        )

    # Run type breakdown
    if "run_type" in df.columns:
        summary["run_type_counts"] = df["run_type"].value_counts().to_dict()

    # Duration statistics
    if "duration_ms" in df.columns:
        summary["duration_stats"] = {
            "mean_ms": df["duration_ms"].mean(),
            "median_ms": df["duration_ms"].median(),
            "min_ms": df["duration_ms"].min(),
            "max_ms": df["duration_ms"].max(),
            "p95_ms": df["duration_ms"].quantile(0.95),
            "p99_ms": df["duration_ms"].quantile(0.99),
        }

    return summary


def get_trace_tree(trace_df: pd.DataFrame) -> List[Dict]:
    """
    Build a tree structure from trace runs based on parent_run_id.

    Args:
        trace_df: DataFrame with runs from a single trace

    Returns:
        List of root run dictionaries with nested children

    Example:
        trace = load_trace_by_id("abc123", "benchmark_xxx")
        tree = get_trace_tree(trace)
        print_trace_tree(tree)
    """
    runs = trace_df.to_dict("records")
    run_dict = {run["id"]: run for run in runs}

    # Build tree
    roots = []
    for run in runs:
        run["children"] = []

    for run in runs:
        parent_id = run.get("parent_run_id")
        if parent_id and parent_id in run_dict:
            run_dict[parent_id]["children"].append(run)
        else:
            roots.append(run)

    return roots


def print_trace_tree(tree: List[Dict], indent: int = 0):
    """
    Pretty print a trace tree.

    Args:
        tree: Tree structure from get_trace_tree()
        indent: Current indentation level (internal use)

    Example:
        trace = load_trace_by_id("abc123", "benchmark_xxx")
        tree = get_trace_tree(trace)
        print_trace_tree(tree)
    """
    for node in tree:
        prefix = "  " * indent
        name = node.get("name", "Unknown")
        run_type = node.get("run_type", "")
        status = node.get("status", "")
        duration = node.get("duration_ms", 0)

        print(f"{prefix}├─ {name} ({run_type}) [{status}] {duration:.0f}ms")

        if node.get("children"):
            print_trace_tree(node["children"], indent + 1)


def export_to_json(
    df: pd.DataFrame,
    output_file: str,
    orient: str = "records",
    indent: int = 2,
):
    """
    Export DataFrame to JSON file.

    Args:
        df: DataFrame to export
        output_file: Output file path
        orient: JSON orientation ('records', 'index', 'columns', etc.)
        indent: JSON indentation

    Example:
        errors = query_traces(df, status="error")
        export_to_json(errors, "errors.json")
    """
    df.to_json(output_file, orient=orient, indent=indent, date_format="iso")
    print(f"✅ Exported {len(df)} runs to {output_file}")


def export_to_csv(df: pd.DataFrame, output_file: str):
    """
    Export DataFrame to CSV file.

    Args:
        df: DataFrame to export
        output_file: Output file path

    Example:
        summary_df = df[["name", "status", "duration_ms", "error"]]
        export_to_csv(summary_df, "summary.csv")
    """
    df.to_csv(output_file, index=False)
    print(f"✅ Exported {len(df)} runs to {output_file}")


def get_benchmark_metadata(
    benchmark_id: str,
    bucket: str = "shortcut-trace-staging",
    region: str = "us-west-1",
) -> Dict:
    """
    Get metadata about a benchmark export from S3.

    Args:
        benchmark_id: Benchmark ID
        bucket: S3 bucket name
        region: AWS region

    Returns:
        Dictionary with metadata (export IDs, file count, total size)

    Example:
        metadata = get_benchmark_metadata("benchmark_20251123_060004_fd128b73")
        print(f"Export has {metadata['file_count']} files")
    """
    import boto3

    s3_client = boto3.client("s3", region_name=region)
    prefix = f"benchmarks/{benchmark_id}/"

    # List all objects
    response = s3_client.list_objects_v2(Bucket=bucket, Prefix=prefix)

    if "Contents" not in response:
        return {"error": "No files found"}

    files = response["Contents"]
    total_size = sum(obj["Size"] for obj in files)

    # Extract export IDs from paths
    export_ids = set()
    for obj in files:
        key = obj["Key"]
        if "export_id=" in key:
            export_id = key.split("export_id=")[1].split("/")[0]
            export_ids.add(export_id)

    return {
        "benchmark_id": benchmark_id,
        "export_ids": list(export_ids),
        "file_count": len(files),
        "total_size_mb": total_size / 1024 / 1024,
        "total_size_gb": total_size / 1024 / 1024 / 1024,
    }


# Example usage and demo
def demo():
    """
    Demo function showing common usage patterns.
    """
    print("=" * 80)
    print("LangSmith Trace Reader Demo")
    print("=" * 80)

    benchmark_id = "benchmark_20251123_060004_fd128b73"

    # Load traces
    print("\n1. Loading all traces...")
    df = load_benchmark_traces(benchmark_id)

    # Get summary
    print("\n2. Summary statistics:")
    summary = get_trace_summary(df)
    print(f"   Total runs: {summary['total_runs']}")
    print(f"   Unique traces: {summary['unique_traces']}")
    print(f"   Error rate: {summary.get('error_rate', 0):.2%}")

    if "duration_stats" in summary:
        print(f"   Mean duration: {summary['duration_stats']['mean_ms']:.0f}ms")
        print(f"   P95 duration: {summary['duration_stats']['p95_ms']:.0f}ms")

    # Show run types
    if "run_type_counts" in summary:
        print("\n3. Run types:")
        for run_type, count in summary["run_type_counts"].items():
            print(f"   {run_type}: {count}")

    # Find errors
    print("\n4. Finding errors...")
    errors = query_traces(df, status="error")
    print(f"   Found {len(errors)} error runs")

    if len(errors) > 0:
        print("\n   Sample errors:")
        for _, row in errors.head(3).iterrows():
            print(f"   - {row['name']}: {row.get('error', 'N/A')[:100]}")

    # Find slow runs
    print("\n5. Finding slow runs (>5s)...")
    slow_runs = query_traces(df, min_duration_ms=5000)
    print(f"   Found {len(slow_runs)} slow runs")

    if len(slow_runs) > 0:
        print("\n   Top 5 slowest runs:")
        slowest = slow_runs.nlargest(5, "duration_ms")
        for _, row in slowest.iterrows():
            print(f"   - {row['name']} ({row['run_type']}): {row['duration_ms']:.0f}ms")

    # Analyze a single trace
    if len(df) > 0:
        print("\n6. Analyzing a single trace...")
        sample_trace_id = df["trace_id"].iloc[0]
        trace = load_trace_by_id(sample_trace_id, benchmark_id)
        print(f"   Trace {sample_trace_id} has {len(trace)} runs")

        print("\n   Trace structure:")
        tree = get_trace_tree(trace)
        print_trace_tree(tree[:1])  # Show first root only

    print("\n" + "=" * 80)
    print("Demo complete!")
    print("=" * 80)


if __name__ == "__main__":
    # Run demo if executed directly
    import sys

    if len(sys.argv) > 1:
        benchmark_id = sys.argv[1]
        print(f"Loading traces for benchmark: {benchmark_id}")
        df = load_benchmark_traces(benchmark_id)
        summary = get_trace_summary(df)

        print("\n" + "=" * 80)
        print("SUMMARY")
        print("=" * 80)
        print(f"Total runs: {summary['total_runs']}")
        print(f"Unique traces: {summary['unique_traces']}")

        if "status_counts" in summary:
            print("\nStatus breakdown:")
            for status, count in summary["status_counts"].items():
                print(f"  {status}: {count}")

        if "duration_stats" in summary:
            print("\nDuration statistics:")
            for stat, value in summary["duration_stats"].items():
                print(f"  {stat}: {value:.2f}")
    else:
        demo()
