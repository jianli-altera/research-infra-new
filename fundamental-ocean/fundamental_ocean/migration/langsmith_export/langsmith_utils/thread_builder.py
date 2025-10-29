#!/usr/bin/env python3
"""
Thread building from LangSmith runs.

Processes batches of runs into conversation threads by:
- Grouping runs by trace_id
- Filtering by error threshold
- Validating thread structure
"""

import json
from typing import Dict, Generator, List

# Valid graph nodes from the LangGraph structure
VALID_GRAPH_NODES = {
    "agent",
    "tool_selector",
    "chat",
    "tools",
    "should_continue",
    "ChatAnthropic",
}

# Valid starting nodes for a complete conversation
VALID_START_NODES = {"tool_selector", "agent"}


def build_threads_from_runs(
    run_batches: Generator[list[Dict], None, None],
    error_threshold: float = 80.0,
) -> Dict[str, List[Dict]]:
    """
    Build conversation threads from batches of runs.

    Processes runs incrementally, filtering by error rate and thread structure.

    Args:
        run_batches: Generator yielding batches of run dictionaries
        error_threshold: Maximum error percentage to accept (default: 80%)

    Returns:
        Dictionary mapping trace_id to list of run dictionaries (the thread)
    """
    all_threads = {}
    total_runs = 0
    total_threads = 0

    for batch in run_batches:
        total_runs += len(batch)

        # Process this batch
        batch_threads = _process_batch_to_threads(batch, error_threshold)
        new_count = 0

        # Add new threads (avoid duplicates)
        for trace_id, thread_runs in batch_threads.items():
            if trace_id not in all_threads:
                all_threads[trace_id] = thread_runs
                new_count += 1

        total_threads = len(all_threads)

        print(
            f"  🧵 Batch: +{new_count} threads "
            f"(total: {total_threads} threads from {total_runs} runs)"
        )

    print(f"✅ Built {total_threads} conversation threads from {total_runs} runs")
    return all_threads


def _process_batch_to_threads(
    runs: List[Dict], error_threshold: float
) -> Dict[str, List[Dict]]:
    """Process a single batch of runs into threads."""
    if not runs:
        return {}

    # Step 1: Group by trace_id
    traces = _group_by_trace_id(runs)

    # Step 2: Filter by error threshold and extract graph nodes
    filtered_runs = _filter_and_extract(traces, error_threshold)

    # Step 3: Build valid threads
    threads = _build_valid_threads(filtered_runs)

    return threads


def _group_by_trace_id(runs: List[Dict]) -> Dict[str, List[Dict]]:
    """Group runs by their trace_id."""
    traces = {}
    for run in runs:
        trace_id = run.get("trace_id")
        if trace_id:
            traces.setdefault(trace_id, []).append(run)
    return traces


def _filter_and_extract(
    traces: Dict[str, List[Dict]], error_threshold: float
) -> List[Dict]:
    """
    Filter traces by error rate and extract graph-level nodes.

    Returns a flat list of graph node runs from valid traces.
    """
    filtered_runs = []

    for trace_id, trace_runs in traces.items():
        error_pct = _calculate_error_percentage(trace_runs)

        if error_pct <= error_threshold:
            # Extract only graph-level nodes
            for run in trace_runs:
                if run.get("name") in VALID_GRAPH_NODES:
                    filtered_runs.append(
                        {
                            "node_name": run["name"],
                            "start_time": run["start_time"],
                            "end_time": run.get("end_time"),
                            "inputs": run["inputs"],
                            "outputs": run["outputs"],
                            "error": run.get("error"),
                            "run_id": run["run_id"],
                            "trace_id": trace_id,
                            "session_id": run.get("session_id"),
                            "parent_run_id": run.get("parent_run_id"),
                            "root_run_id": run.get("root_run_id"),
                            "metadata": run.get("metadata", {}),
                        }
                    )

    return filtered_runs


def _build_valid_threads(runs: List[Dict]) -> Dict[str, List[Dict]]:
    """
    Group runs by trace_id and validate thread structure.

    Only keeps threads that:
    - Start with a valid starting node (tool_selector or agent)
    - Have runs in chronological order
    """
    # Group by trace_id
    trace_groups = {}
    for run in runs:
        trace_id = run["trace_id"]
        trace_groups.setdefault(trace_id, []).append(run)

    # Validate and build threads
    threads = {}

    for trace_id, thread_runs in trace_groups.items():
        # Sort by start time
        thread_runs.sort(key=lambda x: x["start_time"] or "")

        # Validate starting node
        if not thread_runs:
            continue

        first_node = thread_runs[0]["node_name"]
        if first_node not in VALID_START_NODES:
            continue

        # Add turn numbers
        for i, run in enumerate(thread_runs):
            run["turn"] = i + 1

        threads[trace_id] = thread_runs

    return threads


def process_batch_to_threads(
    runs: List[Dict], error_threshold: float = 80.0
) -> Dict[str, List[Dict]]:
    """
    Process a single batch of runs into threads.

    This is a convenience function for processing a single list of runs
    rather than a generator of batches.

    Args:
        runs: List of run dictionaries
        error_threshold: Maximum error percentage to accept (default: 80%)

    Returns:
        Dictionary mapping trace_id to list of run dictionaries (the thread)
    """
    return _process_batch_to_threads(runs, error_threshold)


def _calculate_error_percentage(runs: List[Dict]) -> float:
    """
    Calculate percentage of runs with code execution errors.

    Looks for the specific error pattern:
    - "status": "ERROR"
    - "detail": "Code execution failed"
    - "logs": []
    """
    if not runs:
        return 0.0

    error_count = 0

    for run in runs:
        # Check both outputs and inputs for error pattern
        for field in ["outputs", "inputs"]:
            data = run.get(field, {})
            if not data:
                continue

            # Convert to JSON string to search for escaped error pattern
            data_str = json.dumps(data, default=str)

            # Look for the specific error pattern (in escaped JSON format)
            if (
                '\\"status\\": \\"ERROR\\"' in data_str
                and '\\"detail\\": \\"Code execution failed\\"' in data_str
                and '\\"logs\\": []' in data_str
            ):
                error_count += 1
                break

    return (error_count / len(runs)) * 100.0
