#!/usr/bin/env python3
"""
LangSmith conversation thread processing and filtering.
"""

from typing import Dict, List
from fundamental_ocean.migration.langsmith_utils.error_filtering import (
    get_error_statistics,
    calculate_error_percentage,
)


# Graph-level nodes and edges (from your graph.py)
GRAPH_NODES = {
    "agent",  # Root execution
    "tool_selector",  # Node
    "chat",  # Node
    "tools",  # Node
    "should_continue",  # Edge function (conditional edge)
}


def extract_conversation_threads(
    runs: List[Dict], error_threshold: float = 80.0, limit: int | None = None
) -> Dict:
    """Extract and group runs by conversation threads."""
    # First, let's see what node types and other fields we have
    node_types = set()
    sample_run = None

    for run in runs:
        node_types.add(run["name"])
        if sample_run is None:
            sample_run = run

    print(f"📋 Found node types: {sorted(node_types)}")
    print(f"🔍 Sample run keys: {list(sample_run.keys()) if sample_run else 'None'}")

    # Group by trace_id (individual execution sessions)
    traces = _group_runs_by_trace_id(runs)
    print(f"📊 Found {len(traces)} execution sessions from {len(runs)} total runs")

    # Print error statistics
    _print_error_statistics(traces)

    # Filter by error threshold and extract graph nodes
    valid_runs = _filter_by_error_threshold(traces, error_threshold)

    # Group by trace_id and filter by starting node
    threads = _group_and_filter_by_starting_node(valid_runs)

    # Apply limit to final output if specified
    if limit and len(threads) > limit:
        # Sort by trace_id for consistent ordering, then take first N
        limited_threads = dict(list(sorted(threads.items()))[:limit])
        print(f"📏 Limited output to {limit} traces (from {len(threads)} total)")
        return limited_threads

    return threads


def _group_runs_by_trace_id(runs: List[Dict]) -> Dict[str, List[Dict]]:
    """Group runs by trace_id."""
    traces = {}
    for run in runs:
        if run["trace_id"]:
            traces.setdefault(run["trace_id"], []).append(run)
    return traces


def _print_error_statistics(traces: Dict[str, List[Dict]]) -> None:
    """Print error statistics for the traces."""
    error_stats = get_error_statistics(traces)
    print("📈 Error Statistics:")
    print(f"   Total sessions: {error_stats['total_traces']}")
    print(f"   Average error rate: {error_stats['avg_error_rate']:.1f}%")
    print(f"   Max error rate: {error_stats['max_error_rate']:.1f}%")
    print(f"   Min error rate: {error_stats['min_error_rate']:.1f}%")
    print(f"   Sessions with no errors: {error_stats['traces_with_no_errors']}")


def _filter_by_error_threshold(
    traces: Dict[str, List[Dict]], error_threshold: float
) -> List[Dict]:
    """Filter traces by error threshold and extract graph nodes."""
    filtered_count = 0
    valid_runs = []
    high_error_traces = []

    print(f"🔍 Applying error threshold filter ({error_threshold}%)...")

    for trace_id, trace_runs in traces.items():
        error_pct = calculate_error_percentage(trace_runs)

        if error_pct <= error_threshold:
            # Filter to only the graph nodes we want
            graph_nodes = [r for r in trace_runs if r["name"] in GRAPH_NODES]
            if graph_nodes:  # Only add if we found graph nodes
                for r in graph_nodes:
                    valid_runs.append(
                        {
                            "node_name": r["name"],
                            "start_time": r["start_time"],
                            "inputs": r["inputs"],
                            "outputs": r["outputs"],
                            "error": r["error"],
                            "run_id": r["run_id"],
                            "trace_id": trace_id,
                            "session_id": r.get("session_id"),
                            "parent_run_id": r.get("parent_run_id"),
                            "root_run_id": r.get("root_run_id"),
                        }
                    )
        else:
            filtered_count += 1
            high_error_traces.append((trace_id, error_pct))
            if filtered_count <= 5:  # Show first few filtered traces
                print(f"  🚫 Filtered trace {trace_id}: {error_pct:.1f}% errors")
            elif filtered_count == 6:
                print(
                    f"  ... (showing first 5, {filtered_count - 5} more filtered traces)"
                )

    if high_error_traces:
        avg_filtered_error = sum(pct for _, pct in high_error_traces) / len(
            high_error_traces
        )
        print(f"  📊 Average error rate of filtered traces: {avg_filtered_error:.1f}%")

    print(f"🚫 Filtered {filtered_count} sessions (>{error_threshold}% error rate)")
    print(
        f"✅ Kept {len(valid_runs)} valid runs from graph nodes: {sorted(GRAPH_NODES)}"
    )

    return valid_runs


def _group_and_filter_by_starting_node(valid_runs: List[Dict]) -> Dict[str, List[Dict]]:
    """Group by trace_id and filter out traces with wrong starting nodes."""
    threads = {}
    filtered_trace_ids = []

    # Group by trace_id first
    trace_groups = {}
    for run in valid_runs:
        trace_id = run["trace_id"]
        if trace_id not in trace_groups:
            trace_groups[trace_id] = []
        trace_groups[trace_id].append(run)

    # Process each trace group
    node_filtered_count = 0
    for trace_id, runs in trace_groups.items():
        # Sort by start_time
        runs.sort(key=lambda x: x["start_time"] or "")

        # Filter out traces that start with should_continue
        if runs and not (
            runs[0]["node_name"] == "tool_selector" or runs[0]["node_name"] == "agent"
        ):
            filtered_trace_ids.append(trace_id)
            node_filtered_count += 1
            if node_filtered_count <= 3:  # Show first few
                print(
                    f"  🚫 Filtering trace starting with '{runs[0]['node_name']}': {trace_id}"
                )
            elif node_filtered_count == 4:
                print(
                    f"  ... (and {len(filtered_trace_ids) - 3} more filtered for wrong starting node)"
                )
            continue

        # Add turn numbers and keep this trace
        for i, run in enumerate(runs):
            run["turn"] = i + 1

        threads[trace_id] = runs

    # Summary of node-based filtering
    if node_filtered_count > 0:
        print(
            f"🚫 Filtered {node_filtered_count} additional traces for wrong starting node"
        )

    print(
        f"🧵 Final result: {len(threads)} conversation threads (from {len(trace_groups)} after error filtering)"
    )

    return threads
