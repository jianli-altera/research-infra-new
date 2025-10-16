"""Filter builder functions for constructing WHERE and HAVING clauses.

This module provides functions for building filter conditions from query parameters.
"""

from datetime import datetime
from typing import List, Optional, Tuple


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
) -> Tuple[List[str], List[str]]:
    """Build WHERE and HAVING clauses from filter parameters.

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
        filter: Raw SQL filter (escape hatch)

    Returns:
        Tuple of (where_clauses, having_clauses)
    """

    where_clauses = []
    having_clauses = []
    where_clauses.append(
        "(t.benchmark_run_id IS NOT NULL AND t.benchmark_run_id != '')"
    )

    if benchmark_run_id:
        where_clauses.append(f"t.benchmark_run_id = '{benchmark_run_id}'")
    if task_id:
        where_clauses.append(f"t.task_id = '{task_id}'")
    if agent_name:
        where_clauses.append(f"at.agent_name = '{agent_name}'")
    if model:
        where_clauses.append(f"at.model = '{model}'")
    if code_execution_environment:
        where_clauses.append(
            f"t.code_execution_environment = '{code_execution_environment}'"
        )
    if min_duration_ms:
        where_clauses.append(f"t.duration_ms >= {min_duration_ms}")
    if max_duration_ms:
        where_clauses.append(f"t.duration_ms <= {max_duration_ms}")
    if started_after:
        where_clauses.append(f"t.started_at >= '{started_after.isoformat()}'")
    if started_before:
        where_clauses.append(f"t.started_at <= '{started_before.isoformat()}'")
    if source:
        where_clauses.append(f"t.source = '{source}'")
    if trace_type:
        where_clauses.append(f"t.trace_type = '{trace_type}'")

    # Build HAVING clauses for aggregate conditions
    having_clauses = []

    if min_score is not None:
        having_clauses.append(f"AVG(vr.score) >= {min_score}")
    if max_score is not None:
        having_clauses.append(f"AVG(vr.score) <= {max_score}")

    # Add custom filter (can contain WHERE or HAVING conditions)
    if filter:
        # Simple heuristic: if it contains aggregates, add to HAVING, else WHERE
        if any(
            agg in filter.upper() for agg in ["AVG(", "COUNT(", "SUM(", "MIN(", "MAX("]
        ):
            having_clauses.append(filter)
        else:
            where_clauses.append(filter)

    return where_clauses, having_clauses
