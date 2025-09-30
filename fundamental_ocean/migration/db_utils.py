#!/usr/bin/env python3
"""
Database utility functions for CloudSQL operations.
"""

import json
from typing import Dict, Any, Optional
from uuid import UUID
from datetime import datetime
from fundamental_ocean.models.models import (
    VerificationResult,
    AgentTrace,
    Task,
)
from importlib.resources import files


def sanitize_for_json(obj: Any) -> Any:
    """Recursively convert UUIDs and other non-serializable objects to strings."""
    if isinstance(obj, UUID):
        return str(obj)
    elif isinstance(obj, dict):
        return {key: sanitize_for_json(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_for_json(item) for item in obj]
    elif isinstance(obj, datetime):
        return obj.isoformat()
    else:
        return obj


def model_to_dict(obj) -> Dict[str, Any]:
    """Convert model object to dictionary, handling UUID conversion."""
    result = {}
    for key in dir(obj):
        if not key.startswith("_") and not callable(getattr(obj, key)):
            value = getattr(obj, key)
            # Use the sanitize function to handle all nested UUIDs
            result[key] = sanitize_for_json(value)
    return result


def setup_schema(conn):
    """Setup database schema."""
    schema_sql = files("fundamental_ocean.models").joinpath("schema.sql").read_text()
    with conn.cursor() as cur:
        cur.execute(schema_sql)
        conn.commit()
        print("✅ Database schema setup complete")


def insert_task(conn, task: Task) -> str:
    """Insert task and return task_id."""
    task_dict = model_to_dict(task)

    with conn.cursor() as cur:
        # Check if task already exists
        cur.execute(
            "SELECT task_id FROM tasks WHERE task_id = %s", (task_dict["task_id"],)
        )
        existing = cur.fetchone()
        if existing:
            return existing[0]

        cur.execute(
            """
            INSERT INTO tasks (
                task_id, description, tags, initial_files, reference_data_files,
                golden_files, golden_query, golden_diff, source, metadata
            )
            VALUES (
                %(task_id)s, %(description)s, %(tags)s, %(initial_files)s, 
                %(reference_data_files)s, %(golden_files)s, %(golden_query)s,
                %(golden_diff)s, %(source)s, %(metadata)s
            )
            ON CONFLICT (task_id) DO NOTHING
            RETURNING task_id
        """,
            {
                "task_id": task_dict["task_id"],
                "description": task_dict["description"],
                "tags": task_dict.get("tags", []),
                "initial_files": task_dict.get("initial_files", []),
                "reference_data_files": task_dict.get("reference_data_files", []),
                "golden_files": task_dict.get("golden_files", []),
                "golden_query": task_dict.get("golden_query"),
                "golden_diff": task_dict.get("golden_diff"),
                "source": task_dict["source"],
                "metadata": json.dumps(task_dict.get("metadata"))
                if task_dict.get("metadata")
                else None,
            },
        )
        result = cur.fetchone()
        return result[0] if result else task_dict["task_id"]


def insert_agent_trace(
    conn, agent_trace: AgentTrace, langgraph_trace: Optional[Dict] = None
) -> str:
    """Insert agent trace and return UUID."""
    trace_dict = model_to_dict(agent_trace)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO agent_traces (agent_name, trace_id, message_history, tools, model, langgraph_trace)
            VALUES (%(agent_name)s, %(trace_id)s, %(message_history)s, %(tools)s, %(model)s, %(langgraph_trace)s)
            ON CONFLICT (trace_id) DO NOTHING
            RETURNING id
        """,
            {
                "agent_name": trace_dict["agent_name"],
                "trace_id": trace_dict["trace_id"],
                "message_history": json.dumps(trace_dict["message_history"]),
                "tools": json.dumps(trace_dict.get("tools"))
                if trace_dict.get("tools")
                else None,
                "model": trace_dict["model"],
                "langgraph_trace": json.dumps(langgraph_trace)
                if langgraph_trace
                else None,
            },
        )
        result = cur.fetchone()
        if result:
            return result[0]
        else:
            # Get existing UUID
            cur.execute(
                "SELECT id FROM agent_traces WHERE trace_id = %s",
                (trace_dict["trace_id"],),
            )
            return cur.fetchone()[0]


def insert_execution(
    conn, execution, agent_trace_uuid: str, execution_type: str
) -> Optional[str]:
    """Insert execution (user or benchmark) and return UUID."""
    execution_dict = model_to_dict(execution)

    with conn.cursor() as cur:
        if execution_type == "benchmark":
            # Insert benchmark execution
            cur.execute(
                """
                INSERT INTO traces (
                    trace_type, agent_trace_id, output_files, code_execution_environment,
                    started_at, ended_at, duration_ms, metadata, execution_context,
                    source, benchmark_run_id, task_id, verification_ids
                )
                VALUES (
                    'benchmark', %(agent_trace_id)s, %(output_files)s, 
                    %(code_execution_environment)s, %(started_at)s, %(ended_at)s,
                    %(duration_ms)s, %(metadata)s, %(execution_context)s,
                    %(source)s, %(benchmark_run_id)s, %(task_id)s, %(verification_ids)s
                )
                ON CONFLICT (benchmark_run_id, task_id) DO NOTHING
                RETURNING id
            """,
                {
                    "agent_trace_id": agent_trace_uuid,
                    "output_files": execution_dict.get("output_files", []),
                    "code_execution_environment": execution_dict.get(
                        "code_execution_environment"
                    ),
                    "started_at": execution_dict.get("started_at"),
                    "ended_at": execution_dict.get("ended_at"),
                    "duration_ms": execution_dict.get("duration_ms"),
                    "metadata": json.dumps(execution_dict.get("metadata"))
                    if execution_dict.get("metadata")
                    else None,
                    "execution_context": json.dumps(
                        execution_dict.get("execution_context")
                    )
                    if execution_dict.get("execution_context")
                    else None,
                    "source": execution_dict["source"],
                    "benchmark_run_id": execution_dict.get("benchmark_run_id"),
                    "task_id": execution_dict.get("task_id"),
                    "verification_ids": execution_dict.get("verification_ids", []),
                },
            )
        else:
            # Insert user execution
            cur.execute(
                """
                INSERT INTO traces (
                    trace_type, agent_trace_id, output_files, code_execution_environment,
                    started_at, ended_at, duration_ms, metadata, execution_context,
                    source, initial_files
                )
                VALUES (
                    'user', %(agent_trace_id)s, %(output_files)s, 
                    %(code_execution_environment)s, %(started_at)s, %(ended_at)s,
                    %(duration_ms)s, %(metadata)s, %(execution_context)s,
                    %(source)s, %(initial_files)s
                )
                RETURNING id
            """,
                {
                    "agent_trace_id": agent_trace_uuid,
                    "output_files": execution_dict.get("output_files", []),
                    "code_execution_environment": execution_dict.get(
                        "code_execution_environment"
                    ),
                    "started_at": execution_dict.get("started_at"),
                    "ended_at": execution_dict.get("ended_at"),
                    "duration_ms": execution_dict.get("duration_ms"),
                    "metadata": json.dumps(execution_dict.get("metadata"))
                    if execution_dict.get("metadata")
                    else None,
                    "execution_context": json.dumps(
                        execution_dict.get("execution_context")
                    )
                    if execution_dict.get("execution_context")
                    else None,
                    "source": execution_dict["source"],
                    "initial_files": execution_dict.get("initial_files", []),
                },
            )

        result = cur.fetchone()
        if result:
            return result[0]
        else:
            # For benchmark executions, try to find existing by benchmark_run_id and task_id
            if execution_type == "benchmark":
                cur.execute(
                    "SELECT id FROM traces WHERE benchmark_run_id = %s AND task_id = %s",
                    (
                        execution_dict.get("benchmark_run_id"),
                        execution_dict.get("task_id"),
                    ),
                )
                existing = cur.fetchone()
                return existing[0] if existing else None
            else:
                # For user executions, we can't easily find duplicates, so return None
                return None


def insert_verification_result(
    conn, verification: VerificationResult, trace_uuid: str, verifier_trace_uuid: str
):
    """Insert verification result."""
    verification_dict = model_to_dict(verification)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO verification_results (
                verification_id, trace_id, task_id, benchmark_run_id, type, score, reason, 
                output_files, verifier_trace_id, started_at, ended_at, duration_ms, metadata
            )
            VALUES (
                %(verification_id)s, %(trace_id)s, %(task_id)s, %(benchmark_run_id)s, %(type)s, 
                %(score)s, %(reason)s, %(output_files)s, %(verifier_trace_id)s, %(started_at)s, 
                %(ended_at)s, %(duration_ms)s, %(metadata)s
            )
            ON CONFLICT (trace_id, verification_id) DO NOTHING
        """,
            {
                "verification_id": verification_dict["verification_id"],
                "trace_id": trace_uuid,
                "task_id": verification_dict["task_id"],
                "benchmark_run_id": verification_dict["benchmark_run_id"],
                "type": verification_dict.get("type"),
                "score": verification_dict.get("score"),
                "reason": verification_dict.get("reason"),
                "output_files": verification_dict.get("output_files", []),
                "verifier_trace_id": verifier_trace_uuid,
                "started_at": verification_dict.get("started_at"),
                "ended_at": verification_dict.get("ended_at"),
                "duration_ms": verification_dict.get("duration_ms"),
                "metadata": json.dumps(verification_dict.get("metadata"))
                if verification_dict.get("metadata")
                else None,
            },
        )


def insert_user_execution_trace(conn, execution, agent_trace_uuid: str) -> str:
    """Insert user execution trace and return UUID."""
    execution_dict = model_to_dict(execution)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO traces (
                trace_type, agent_trace_id, output_files, code_execution_environment,
                started_at, ended_at, duration_ms, metadata, execution_context,
                source, initial_files
            )
            VALUES (
                'user', %(agent_trace_id)s, %(output_files)s, 
                %(code_execution_environment)s, %(started_at)s, %(ended_at)s,
                %(duration_ms)s, %(metadata)s, %(execution_context)s,
                'user', %(initial_files)s
            )
            RETURNING id
        """,
            {
                "agent_trace_id": agent_trace_uuid,
                "output_files": execution_dict.get("output_files", []),
                "code_execution_environment": execution_dict.get(
                    "code_execution_environment"
                ),
                "started_at": execution_dict.get("started_at"),
                "ended_at": execution_dict.get("ended_at"),
                "duration_ms": execution_dict.get("duration_ms"),
                "metadata": json.dumps(execution_dict.get("metadata"))
                if execution_dict.get("metadata")
                else None,
                "execution_context": json.dumps(execution_dict.get("execution_context"))
                if execution_dict.get("execution_context")
                else None,
                "initial_files": execution_dict.get("initial_files", []),
            },
        )

        return cur.fetchone()[0]


def trace_already_exists(conn, trace_id: str) -> bool:
    """Check if a trace with the given trace_id already exists."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) FROM agent_traces WHERE trace_id = %s", (trace_id,)
        )
        count = cur.fetchone()[0]
        return count > 0
