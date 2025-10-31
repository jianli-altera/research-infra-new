"""Filter builder functions for constructing WHERE and HAVING clauses.

This module provides functions for building filter conditions from query parameters.
"""

from datetime import datetime
from typing import Any, List, Optional, Tuple


def build_filters(
    *,
    benchmark_run_id: Optional[str] = None,
    task_id: Optional[str] = None,
    agent_name: Optional[str] = None,
    model: Optional[str] = None,
    code_execution_environment: Optional[str] = None,
    min_score: Optional[float] = None,
    max_score: Optional[float] = None,
    min_duration_ms: Optional[int] = None,
    max_duration_ms: Optional[int] = None,
    started_after: Optional[datetime] = None,
    started_before: Optional[datetime] = None,
    source: Optional[str] = None,
    trace_type: Optional[str] = None,
    filter: Optional[str] = None,
) -> Tuple[List[str], List[str], List[Any]]:
    """Build WHERE and HAVING clauses from filter parameters with parameterized queries.

    Args:
        benchmark_run_id: Filter by benchmark run ID
        task_id: Filter by task ID
        agent_name: Filter by agent name
        model: Filter by model name
        code_execution_environment: Filter by execution environment
        min_score: Minimum average verification score
        max_score: Maximum average verification score
        min_duration_ms: Minimum execution duration
        max_duration_ms: Maximum execution duration
        started_after: Filter executions started after datetime
        started_before: Filter executions started before datetime
        source: Filter by source (user/benchmark)
        trace_type: Filter by trace type
        filter: Raw SQL filter (escape hatch - use with caution)

    Returns:
        Tuple of (where_clauses, having_clauses, params)
        - where_clauses: List of WHERE condition strings with %s placeholders
        - having_clauses: List of HAVING condition strings with %s placeholders
        - params: List of parameter values corresponding to placeholders
    """

    where_clauses = []
    having_clauses = []
    params = []

    where_clauses.append(
        "(t.benchmark_run_id IS NOT NULL AND t.benchmark_run_id != '')"
    )

    if benchmark_run_id:
        where_clauses.append("t.benchmark_run_id = %s")
        params.append(benchmark_run_id)

    if task_id:
        where_clauses.append("t.task_id = %s")
        params.append(task_id)

    if agent_name:
        where_clauses.append(
            "EXISTS (SELECT 1 FROM agent_traces at_filter WHERE at_filter.id = ANY(t.agent_trace_ids) AND at_filter.agent_name = %s)"
        )
        params.append(agent_name)

    if model:
        where_clauses.append(
            "EXISTS (SELECT 1 FROM agent_traces at_filter WHERE at_filter.id = ANY(t.agent_trace_ids) AND at_filter.model = %s)"
        )
        params.append(model)

    if code_execution_environment:
        where_clauses.append("t.code_execution_environment = %s")
        params.append(code_execution_environment)

    if min_duration_ms:
        where_clauses.append("t.duration_ms >= %s")
        params.append(min_duration_ms)

    if max_duration_ms:
        where_clauses.append("t.duration_ms <= %s")
        params.append(max_duration_ms)

    if started_after:
        where_clauses.append("t.started_at >= %s")
        params.append(started_after)

    if started_before:
        where_clauses.append("t.started_at <= %s")
        params.append(started_before)

    if source:
        where_clauses.append("t.source = %s")
        params.append(source)

    if trace_type:
        where_clauses.append("t.trace_type = %s")
        params.append(trace_type)

    # Build HAVING clauses for aggregate conditions
    if min_score is not None:
        having_clauses.append("AVG(vr.score) >= %s")
        params.append(min_score)

    if max_score is not None:
        having_clauses.append("AVG(vr.score) <= %s")
        params.append(max_score)

    # Add custom filter (can contain WHERE or HAVING conditions)
    # WARNING: This is an escape hatch that bypasses parameterization
    # Only use with trusted input, never with user input
    if filter:
        # Simple heuristic: if it contains aggregates, add to HAVING, else WHERE
        if any(
            agg in filter.upper() for agg in ["AVG(", "COUNT(", "SUM(", "MIN(", "MAX("]
        ):
            having_clauses.append(filter)
        else:
            where_clauses.append(filter)

    return where_clauses, having_clauses, params
