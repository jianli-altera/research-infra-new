"""Summary statistics for CLI output."""

from typing import List, Dict, Any
from datetime import datetime


def print_execution_summary(results, filters):
    """Print summary statistics for execution query results.

    Args:
        results: List of execution dictionaries or Pydantic models
        filters: Dictionary of applied filters
    """
    if not results:
        return

    # Convert Pydantic models to dicts for processing
    if results and hasattr(results[0], 'model_dump'):
        results = [r.model_dump() for r in results]

    # Calculate statistics
    scores = [
        r["avg_verification_score"] for r in results if r.get("avg_verification_score")
    ]
    durations = [r["duration_ms"] for r in results if r.get("duration_ms")]

    print("\n📊 Query Summary:", file=sys.stderr)
    print(f"   Results: {len(results)}", file=sys.stderr)

    # Show applied filters
    filter_strs = []
    if filters.get("benchmark_run_id"):
        filter_strs.append(f"benchmark_run_id={filters['benchmark_run_id']}")
    if filters.get("min_score"):
        filter_strs.append(f"min_score>={filters['min_score']}")
    if filters.get("agent_name"):
        filter_strs.append(f"agent={filters['agent_name']}")
    if filters.get("code_execution_environment"):
        filter_strs.append(f"env={filters['code_execution_environment']}")
    if filters.get("filter"):
        filter_strs.append(f"filter={filters['filter']}")

    if filter_strs:
        print(f"   Filters: {', '.join(filter_strs)}", file=sys.stderr)

    # Verification score statistics
    if scores:
        avg_score = sum(scores) / len(scores)
        min_score = min(scores)
        max_score = max(scores)
        print(
            f"   Avg score: {avg_score:.2f} (range: {min_score:.2f}-{max_score:.2f})",
            file=sys.stderr,
        )

    # Duration statistics
    if durations:
        avg_duration = sum(durations) / len(durations)
        min_duration = min(durations)
        max_duration = max(durations)
        print(
            f"   Avg duration: {avg_duration / 1000:.1f}s (range: {min_duration / 1000:.1f}s-{max_duration / 1000:.1f}s)",
            file=sys.stderr,
        )

    # Agent breakdown
    agents = {}
    for r in results:
        agent = r.get("agent_trace", {}).get("agent_name", "unknown")
        agents[agent] = agents.get(agent, 0) + 1

    if len(agents) > 1:
        print(
            f"   Agents: {', '.join(f'{k}={v}' for k, v in agents.items())}",
            file=sys.stderr,
        )

    # Timestamp
    print(f"   Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr)
    print("", file=sys.stderr)


def print_task_summary(results, filters):
    """Print summary statistics for task query results."""
    if not results:
        return

    # Convert Pydantic models to dicts for processing
    if results and hasattr(results[0], 'model_dump'):
        results = [r.model_dump() for r in results]

    print("\n📊 Query Summary:", file=sys.stderr)
    print(f"   Results: {len(results)}", file=sys.stderr)

    # Show applied filters
    filter_strs = []
    if filters.get("task_id"):
        filter_strs.append(f"task_id={filters['task_id']}")
    if filters.get("source"):
        filter_strs.append(f"source={filters['source']}")
    if filters.get("split"):
        filter_strs.append(f"split={filters['split']}")
    if filters.get("filter"):
        filter_strs.append(f"filter={filters['filter']}")

    if filter_strs:
        print(f"   Filters: {', '.join(filter_strs)}", file=sys.stderr)

    # Source breakdown
    sources = {}
    for r in results:
        source = r.get("source", "unknown")
        sources[source] = sources.get(source, 0) + 1

    if sources:
        print(
            f"   Sources: {', '.join(f'{k}={v}' for k, v in sources.items())}",
            file=sys.stderr,
        )

    print(f"   Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr)
    print("", file=sys.stderr)


def print_verification_summary(results, filters):
    """Print summary statistics for verification query results."""
    if not results:
        return

    # Convert Pydantic models to dicts for processing
    if results and hasattr(results[0], 'model_dump'):
        results = [r.model_dump() for r in results]

    scores = [r["score"] for r in results if r.get("score") is not None]

    print("\n📊 Query Summary:", file=sys.stderr)
    print(f"   Results: {len(results)}", file=sys.stderr)

    # Show applied filters
    filter_strs = []
    if filters.get("trace_id"):
        filter_strs.append(f"trace_id={filters['trace_id']}")
    if filters.get("benchmark_run_id"):
        filter_strs.append(f"benchmark_run_id={filters['benchmark_run_id']}")
    if filters.get("min_score"):
        filter_strs.append(f"min_score>={filters['min_score']}")
    if filters.get("filter"):
        filter_strs.append(f"filter={filters['filter']}")

    if filter_strs:
        print(f"   Filters: {', '.join(filter_strs)}", file=sys.stderr)

    # Score statistics
    if scores:
        avg_score = sum(scores) / len(scores)
        min_score = min(scores)
        max_score = max(scores)
        print(
            f"   Avg score: {avg_score:.2f} (range: {min_score:.2f}-{max_score:.2f})",
            file=sys.stderr,
        )

    print(f"   Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr)
    print("", file=sys.stderr)


import sys
