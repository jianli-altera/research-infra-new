"""
Database utilities for linking benchmarks to traces.
"""

import json
from typing import Dict, List, Optional

from psycopg2.extras import RealDictCursor

from fundamental_ocean.models.models import AgentTrace


def find_trace_by_client_id(conn, client_id: str) -> Optional[Dict]:
    """Find trace in PostgreSQL by client_id in langgraph_trace metadata."""
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT 
                t.id as trace_id,
                t.trace_type,
                t.agent_trace_id,
                t.output_files,
                t.code_execution_environment,
                t.started_at,
                t.ended_at,
                t.duration_ms,
                t.metadata,
                t.execution_context,
                t.source,
                t.initial_files,
                t.benchmark_run_id,
                t.task_id,
                t.verification_ids,
                t.created_at,
                t.updated_at,
                at.id as agent_trace_table_id,
                at.trace_id as agent_trace_id,
                at.message_history,
                at.tools,
                at.model,
                at.agent_name,
                at.langgraph_trace
            FROM 
                traces t 
            JOIN 
                agent_traces at 
            ON 
                t.agent_trace_id = at.id 
            WHERE 
                at.langgraph_trace->'runs'->0->'metadata'->>'client_id' = %s
              AND t.code_execution_environment = 'excel'
            LIMIT 1
        """,
            (client_id,),
        )
        result = cur.fetchone()
        if result:
            # Rename trace_id back to id for compatibility
            result["id"] = result["trace_id"]
        return result


def insert_verifier_trace(conn, verifier_trace: AgentTrace) -> str:
    """Insert a verifier agent trace and return its UUID."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO agent_traces (agent_name, trace_id, message_history, tools, model)
            VALUES (%(agent_name)s, %(trace_id)s, %(message_history)s, %(tools)s, %(model)s)
            RETURNING id
        """,
            {
                "agent_name": verifier_trace.agent_name,
                "trace_id": verifier_trace.trace_id,
                "message_history": json.dumps(verifier_trace.message_history),
                "tools": None,
                "model": verifier_trace.model,
            },
        )
        return cur.fetchone()[0]


def insert_verification_result(
    conn,
    verification: Dict,
    trace_id: str,
    benchmark_run_id: str,
    verifier_trace_uuid: str,
) -> None:
    """Insert a verification result."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO verification_results (
                verification_id, trace_id, task_id, benchmark_run_id, type, score, reason,
                output_files, verifier_trace_id, duration_ms, metadata
            )
            VALUES (
                %(verification_id)s, %(trace_id)s, %(task_id)s, %(benchmark_run_id)s,
                %(type)s, %(score)s, %(reason)s, %(output_files)s, %(verifier_trace_id)s,
                %(duration_ms)s, %(metadata)s
            )
        """,
            {
                "verification_id": verification["verification_id"],
                "trace_id": trace_id,
                "task_id": verification["task_id"],
                "benchmark_run_id": benchmark_run_id,
                "type": verification["type"],
                "score": verification["score"],
                "reason": verification["reason"],
                "output_files": verification["output_files"],
                "verifier_trace_id": verifier_trace_uuid,
                "duration_ms": verification["duration_ms"],
                "metadata": json.dumps(verification["metadata"]),
            },
        )


def update_trace_as_benchmark(
    conn,
    trace_id: str,
    task_id: str,
    benchmark_run_id: str,
    verification_ids: List[str],
    output_files: Optional[List[str]] = None,
) -> None:
    """Update an existing trace to be a benchmark trace."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE traces
            SET 
                source = 'benchmark',
                trace_type = 'benchmark',
                task_id = %(task_id)s,
                benchmark_run_id = %(benchmark_run_id)s,
                verification_ids = %(verification_ids)s,
                output_files = %(output_files)s,
                updated_at = NOW()
            WHERE id = %(trace_id)s
        """,
            {
                "task_id": task_id,
                "benchmark_run_id": benchmark_run_id,
                "verification_ids": verification_ids,
                "output_files": output_files or [],
                "trace_id": trace_id,
            },
        )
