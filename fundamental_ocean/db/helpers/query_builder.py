"""SQL query builder functions for execution queries.

This module provides functions for constructing SQL queries,
separating SQL generation from business logic.
"""

from typing import List, Optional


def build_select_query(
    where_clauses: List[str], having_clauses: List[str], limit: Optional[int] = None
) -> str:
    """Build the main SELECT query for executions.

    Args:
        where_clauses: List of WHERE conditions
        having_clauses: List of HAVING conditions
        limit: Optional result limit

    Returns:
        Complete SQL query string
    """
    query = """
    SELECT
        t.id,
        t.trace_type,
        t.task_id,
        t.benchmark_run_id,
        t.agent_trace_id,
        t.code_execution_environment,
        t.output_files,
        t.metadata,
        t.execution_context,
        t.started_at,
        t.ended_at,
        t.duration_ms,
        t.source,
        t.verification_ids,
        -- Full agent trace content
        jsonb_build_object(
            'id', at.id,
            'agent_name', at.agent_name,
            'trace_id', at.trace_id,
            'message_history', at.message_history,
            'tools', at.tools,
            'model', at.model,
            'langgraph_trace', at.langgraph_trace,
            'created_at', at.created_at
        ) as agent_trace,
        -- Aggregate verification scores
        ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
        COUNT(vr.verification_id) as verification_count,
        ROUND(MIN(vr.score)::numeric, 2) as min_verification_score,
        ROUND(MAX(vr.score)::numeric, 2) as max_verification_score
    FROM traces t
    LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
    LEFT JOIN verification_results vr ON t.id = vr.trace_id
    """

    if where_clauses:
        query += " WHERE " + " AND ".join(where_clauses)

    query += """
    GROUP BY t.id, t.trace_type, t.task_id, t.benchmark_run_id, t.agent_trace_id,
             t.code_execution_environment, t.output_files, t.metadata, t.execution_context,
             t.started_at, t.ended_at, t.duration_ms, t.source, t.verification_ids,
             at.id, at.agent_name, at.trace_id, at.message_history, at.tools, at.model,
             at.langgraph_trace, at.created_at
    """

    if having_clauses:
        query += " HAVING " + " AND ".join(having_clauses)

    query += " ORDER BY avg_verification_score DESC NULLS LAST, t.started_at DESC"

    if limit:
        query += f" LIMIT {limit}"

    return query


def build_count_query(where_clauses: List[str], having_clauses: List[str]) -> str:
    """Build COUNT query for executions.

    Args:
        where_clauses: List of WHERE conditions
        having_clauses: List of HAVING conditions

    Returns:
        Complete COUNT query string
    """
    query = """
    SELECT COUNT(*) as count
    FROM (
        SELECT t.id
        FROM traces t
        LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
        LEFT JOIN verification_results vr ON t.id = vr.trace_id
    """

    if where_clauses:
        query += " WHERE " + " AND ".join(where_clauses)

    query += " GROUP BY t.id"

    if having_clauses:
        query += " HAVING " + " AND ".join(having_clauses)

    query += ") as subquery"

    return query


def build_verification_query() -> str:
    """Build query to fetch full verification details.

    Returns:
        SQL query to fetch verifications (use with trace_id parameter)
    """
    return """
    SELECT
        vr.verification_id,
        vr.trace_id,
        vr.task_id,
        vr.benchmark_run_id,
        vr.type as verification_type,
        vr.score,
        vr.reason,
        vr.output_files,
        vr.started_at as verification_started_at,
        vr.ended_at as verification_ended_at,
        vr.duration_ms as verification_duration_ms,
        vr.metadata as verification_metadata,
        -- Include verifier agent trace if exists
        CASE
            WHEN vr.verifier_trace_id IS NOT NULL THEN
                jsonb_build_object(
                    'id', vat.id,
                    'agent_name', vat.agent_name,
                    'trace_id', vat.trace_id,
                    'message_history', vat.message_history,
                    'tools', vat.tools,
                    'model', vat.model,
                    'langgraph_trace', vat.langgraph_trace,
                    'created_at', vat.created_at
                )
            ELSE NULL
        END as verifier_agent_trace
    FROM verification_results vr
    LEFT JOIN agent_traces vat ON vr.verifier_trace_id = vat.id
    WHERE vr.trace_id = %s
    ORDER BY vr.verification_id
    """


def build_benchmark_runs_query(
    where_clauses: List[str], limit: Optional[int] = None
) -> str:
    """Build query for benchmark run statistics.

    Args:
        where_clauses: List of WHERE conditions
        limit: Optional result limit

    Returns:
        SQL query for benchmark run aggregates
    """
    query = """
    SELECT
        t.benchmark_run_id,
        t.code_execution_environment,
        COUNT(DISTINCT t.task_id) as task_count,
        ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
        COUNT(vr.verification_id) as total_verifications,
        ROUND(MIN(vr.score)::numeric, 2) as min_score,
        ROUND(MAX(vr.score)::numeric, 2) as max_score,
        MIN(t.started_at) as earliest_start,
        MAX(t.ended_at) as latest_end
    FROM traces t
    LEFT JOIN verification_results vr ON t.id = vr.trace_id
    """

    if where_clauses:
        query += " WHERE " + " AND ".join(where_clauses)

    query += """
    GROUP BY t.benchmark_run_id, t.code_execution_environment
    ORDER BY t.benchmark_run_id DESC
    """

    if limit:
        query += f" LIMIT {limit}"

    return query
