#!/usr/bin/env python3
"""
Error filtering utilities for LangSmith runs.
"""

import json
from typing import Dict, List, Optional


def calculate_error_percentage(runs: List[Dict]) -> float:
    """Calculate percentage of runs with code execution failed errors."""
    if not runs:
        return 0.0

    error_count = 0

    for run in runs:
        has_error = False

        # Check outputs and inputs for error pattern
        for field in ["outputs", "inputs"]:
            data = run.get(field, {})
            if data:
                data_str = json.dumps(data, default=str)
                # Check for the specific error pattern components (escaped JSON)
                if (
                    '\\"status\\": \\"ERROR\\"' in data_str
                    and '\\"detail\\": \\"Code execution failed\\"' in data_str
                    and '\\"logs\\": []' in data_str
                ):
                    has_error = True
                    break

        if has_error:
            error_count += 1

    return (error_count / len(runs)) * 100.0


def filter_runs_by_error_threshold(
    traces: Dict[str, List[Dict]],
    error_threshold: float = 80.0,
    graph_nodes: Optional[set] = None,
) -> tuple[List[Dict], int]:
    """
    Filter runs by error threshold and return valid runs and filtered count.

    Args:
        traces: Dictionary mapping trace_id to list of runs
        error_threshold: Maximum error percentage to accept (default: 80%)
        graph_nodes: Set of node names to extract (default: {"agent"})

    Returns:
        Tuple of (valid_runs, filtered_count)
    """
    if graph_nodes is None:
        graph_nodes = {"agent"}

    filtered_count = 0
    valid_runs = []

    for trace_id, trace_runs in traces.items():
        error_pct = calculate_error_percentage(trace_runs)

        if error_pct <= error_threshold:
            # Extract only specified graph-level nodes
            graph_run_nodes = [r for r in trace_runs if r["name"] in graph_nodes]
            for r in graph_run_nodes:
                valid_runs.append(
                    {
                        "node_name": r["name"],
                        "start_time": r["start_time"],
                        "inputs": r["inputs"],
                        "outputs": r["outputs"],
                        "error": r["error"],
                        "run_id": r["run_id"],
                        "trace_id": trace_id,
                    }
                )
        else:
            filtered_count += 1

    return valid_runs, filtered_count


def get_error_statistics(traces: Dict[str, List[Dict]]) -> Dict:
    """Get error statistics for a set of traces."""
    total_traces = len(traces)
    error_percentages = []

    for trace_runs in traces.values():
        error_pct = calculate_error_percentage(trace_runs)
        error_percentages.append(error_pct)

    if not error_percentages:
        return {
            "total_traces": 0,
            "avg_error_rate": 0,
            "max_error_rate": 0,
            "min_error_rate": 0,
            "traces_with_no_errors": 0,
        }

    return {
        "total_traces": total_traces,
        "avg_error_rate": sum(error_percentages) / len(error_percentages),
        "max_error_rate": max(error_percentages),
        "min_error_rate": min(error_percentages),
        "traces_with_no_errors": sum(1 for pct in error_percentages if pct == 0),
    }
