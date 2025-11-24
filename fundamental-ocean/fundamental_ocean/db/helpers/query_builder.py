"""SQL query builder functions for execution queries.

This module provides functions for constructing SQL queries,
separating SQL generation from business logic.
"""

from typing import Any, List, Optional, Tuple


def build_full_executions_query(
    where_clauses: List[str], having_clauses: List[str], limit: Optional[int]
) -> Tuple[str, List[Any]]:
    """Build the SQL query for executions with parameterized LIMIT.
    This query returns full data including agent traces and aggregated verification stats.
    Full verification details are fetched separately.

    Returns:
        Tuple of (query_string, params_list)
    """
    query = """
        SELECT
            t.id as trace_id,
            t.id as execution_id,
            t.trace_type,
            t.task_id,
            t.benchmark_run_id,
            t.agent_trace_ids,
            t.code_execution_environment,
            t.output_files,
            t.metadata,
            t.execution_context,
            t.started_at,
            t.ended_at,
            t.duration_ms,
            t.status,
            t.status_reason,
            t.source,
            t.verification_ids,
            -- Array of agent trace objects (aggregated from all linked agent traces)
            COALESCE(
                (
                    SELECT jsonb_agg(
                        jsonb_build_object(
                            'id', at_inner.id,
                            'agent_trace_id', at_inner.id,
                            'agent_name', at_inner.agent_name,
                            'trace_id', at_inner.trace_id,
                            'message_history', at_inner.message_history,
                            'tools', at_inner.tools,
                            'model', at_inner.model,
                            'langgraph_trace', at_inner.langgraph_trace,
                            'created_at', at_inner.created_at
                        )
                    )
                    FROM agent_traces at_inner
                    WHERE at_inner.id = ANY(t.agent_trace_ids)
                ),
                '[]'::jsonb
            ) as agent_traces,
            -- Aggregate verification scores (filtering out invalid scores)
            ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
            COUNT(vr.verification_id) as verification_count,
            ROUND(MIN(vr.score)::numeric, 2) as min_verification_score,
            ROUND(MAX(vr.score)::numeric, 2) as max_verification_score
        FROM executions t
        LEFT JOIN verification_results vr ON t.id = vr.trace_id
            AND vr.score >= 0 AND vr.score <= 10
        """
    if where_clauses:
        query += " WHERE " + " AND ".join(where_clauses)
    query += """
        GROUP BY t.id, t.trace_type, t.task_id, t.benchmark_run_id, t.agent_trace_ids,
                 t.code_execution_environment, t.output_files, t.metadata, t.execution_context,
                 t.started_at, t.ended_at, t.duration_ms, t.status, t.status_reason, t.source, t.verification_ids
        """
    if having_clauses:
        query += " HAVING " + " AND ".join(having_clauses)
    query += " ORDER BY avg_verification_score DESC NULLS LAST, t.started_at DESC"

    params = []
    if limit:
        # Validate and sanitize limit
        limit = int(limit)
        limit = max(1, min(limit, 10000))
        query += " LIMIT %s"
        params.append(limit)

    return query, params


def build_select_query(
    where_clauses: List[str],
    having_clauses: List[str],
    limit: Optional[int] = None,
    include_fields: Optional[List[str]] = None,
) -> Tuple[str, List[Any]]:
    """Build the main SELECT query for executions.

    Args:
        where_clauses: List of WHERE conditions
        having_clauses: List of HAVING conditions
        limit: Optional result limit

    Returns:
        Tuple of (query_string, params_list)
    """
    """Build the SQL query for executions with optional column selection and join optimization."""
    # Backwards compatibility: use original query if no include_fields specified
    if include_fields is None:
        return build_full_executions_query(where_clauses, having_clauses, limit)

    # Determine which joins are needed based on requested fields
    needs_agent_traces = any(
        field in include_fields for field in ["agent_traces", "agent_name", "model"]
    )
    needs_verification_results = any(
        field in include_fields
        for field in [
            "avg_verification_score",
            "verification_count",
            "min_verification_score",
            "max_verification_score",
        ]
    )

    # Always include minimum required fields for model validation
    required_fields = ["execution_id", "source", "trace_type"]

    # Combine requested fields with required fields
    all_fields = list(set(include_fields + required_fields))

    # Build SELECT clause based on all fields
    select_parts = []
    for field in all_fields:
        if field == "execution_id":
            select_parts.append("t.id as execution_id")
        elif field == "trace_type":
            select_parts.append("t.trace_type")
        elif field == "task_id":
            select_parts.append("t.task_id")
        elif field == "benchmark_run_id":
            select_parts.append("t.benchmark_run_id")
        elif field == "agent_trace_ids":
            select_parts.append("t.agent_trace_ids")
        elif field == "code_execution_environment":
            select_parts.append("t.code_execution_environment")
        elif field == "started_at":
            select_parts.append("t.started_at")
        elif field == "ended_at":
            select_parts.append("t.ended_at")
        elif field == "duration_ms":
            select_parts.append("t.duration_ms")
        elif field == "source":
            select_parts.append("t.source")
        elif field == "verification_ids":
            select_parts.append("t.verification_ids")
        elif field == "output_files":
            select_parts.append("t.output_files")
        elif field == "metadata":
            select_parts.append("t.metadata")
        elif field == "execution_context":
            select_parts.append("t.execution_context")
        elif field == "status":
            select_parts.append("t.status")
        elif field == "status_reason":
            select_parts.append("t.status_reason")
        elif field == "agent_traces":
            select_parts.append("""COALESCE(
                (
                    SELECT jsonb_agg(
                        jsonb_build_object(
                            'id', at_inner.id,
                            'agent_trace_id', at_inner.id,
                            'agent_name', at_inner.agent_name,
                            'trace_id', at_inner.trace_id,
                            'message_history', at_inner.message_history,
                            'tools', at_inner.tools,
                            'model', at_inner.model,
                            'langgraph_trace', at_inner.langgraph_trace,
                            'created_at', at_inner.created_at
                        )
                    )
                    FROM agent_traces at_inner
                    WHERE at_inner.id = ANY(t.agent_trace_ids)
                ),
                '[]'::jsonb
            ) as agent_traces""")
        elif field == "avg_verification_score":
            select_parts.append(
                "ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score"
            )
        elif field == "verification_count":
            select_parts.append("COUNT(vr.verification_id) as verification_count")
        elif field == "min_verification_score":
            select_parts.append(
                "ROUND(MIN(vr.score)::numeric, 2) as min_verification_score"
            )
        elif field == "max_verification_score":
            select_parts.append(
                "ROUND(MAX(vr.score)::numeric, 2) as max_verification_score"
            )

    query = "SELECT\n    " + ",\n    ".join(select_parts) + "\nFROM executions t"

    # No explicit JOIN needed for agent_traces anymore - using subqueries

    if needs_verification_results:
        query += "\nLEFT JOIN verification_results vr ON t.id = vr.trace_id"

    # Add WHERE clause
    if where_clauses:
        query += "\nWHERE " + " AND ".join(where_clauses)

    # Add GROUP BY only if we have aggregate columns
    if needs_verification_results:
        group_by_parts = [
            "t.id",
            "t.trace_type",
            "t.task_id",
            "t.benchmark_run_id",
            "t.agent_trace_ids",
            "t.code_execution_environment",
            "t.started_at",
            "t.ended_at",
            "t.duration_ms",
            "t.status",
            "t.status_reason",
            "t.source",
            "t.verification_ids",
            "t.output_files",
            "t.metadata",
            "t.execution_context",
        ]

        query += f"\nGROUP BY {', '.join(group_by_parts)}"

    # Add HAVING clause
    if having_clauses:
        query += "\nHAVING " + " AND ".join(having_clauses)

    # Add ORDER BY
    if "avg_verification_score" in include_fields:
        query += "\nORDER BY avg_verification_score DESC NULLS LAST, t.started_at DESC"
    else:
        query += "\nORDER BY t.started_at DESC"

    # Add LIMIT with parameterization
    params = []
    if limit:
        # Validate and sanitize limit
        limit = int(limit)
        limit = max(1, min(limit, 10000))
        query += "\nLIMIT %s"
        params.append(limit)

    return query, params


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
        FROM executions t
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
) -> Tuple[str, List[Any]]:
    """Build query for benchmark run statistics.

    Args:
        where_clauses: List of WHERE conditions
        limit: Optional result limit

    Returns:
        Tuple of (SQL query for benchmark run aggregates, list of parameters)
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
    FROM executions t
    LEFT JOIN verification_results vr ON t.id = vr.trace_id
    """

    if where_clauses:
        query += " WHERE " + " AND ".join(where_clauses)

    query += """
    GROUP BY t.benchmark_run_id, t.code_execution_environment
    ORDER BY t.benchmark_run_id DESC
    """

    params = []
    if limit:
        # Validate and sanitize limit
        limit = int(limit)
        limit = max(1, min(limit, 10000))
        query += " LIMIT %s"
        params.append(limit)

    return query, params
