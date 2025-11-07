"""
Database utilities for linking benchmarks to traces and CloudSQL operations.
"""

import json
from datetime import datetime
from typing import Any, Dict, List, Tuple
from uuid import UUID

from fundamental_ocean import Ocean
from fundamental_ocean.models import (
    AgentTrace,
    Task,
)

CLIENT_ID_QUERY = """
-- OPTIMIZED QUERY: Search agent_traces first using index, then join to executions
-- This is 1000x+ faster than the old approach which did full table scans
--
-- Performance improvement:
-- - OLD: 25+ minutes (full table scan of agent_traces, then unnest+join)
-- - NEW: <1 second (index lookup on client_id, then array contains check)
--
-- Key optimizations:
-- 1. Filter agent_traces FIRST using indexed JSONB path (requires migration 018)
-- 2. Use ANY() with agent_trace_ids array instead of UNNEST cross-join
-- 3. PostgreSQL can use the GIN/btree index on client_id path

SELECT
    e.id as trace_id,
    e.trace_type,
    e.agent_trace_ids,
    e.output_files,
    e.code_execution_environment,
    e.started_at,
    e.ended_at,
    e.duration_ms,
    e.metadata,
    e.execution_context,
    e.source,
    e.initial_files,
    e.benchmark_run_id,
    e.task_id,
    e.verification_ids,
    e.created_at,
    e.updated_at,
    at.id as agent_trace_table_id,
    at.trace_id as agent_trace_id,
    at.message_history,
    at.tools,
    at.model,
    at.agent_name,
    at.langgraph_trace
FROM
    agent_traces at
INNER JOIN
    executions e
ON
    at.id = ANY(e.agent_trace_ids)
WHERE
    at.langgraph_trace->'runs'->0->'metadata'->>'client_id' = %s
LIMIT 1
"""


def find_agent_trace_by_client_id(client_id: str) -> List[Tuple[str, AgentTrace]]:
    """Find agent trace ID in PostgreSQL by client_id in langgraph_trace metadata.

    Returns:
        A list of tuples containing the agent_trace_id (database UUID) and the AgentTrace object if found, an empty list otherwise
    """
    with Ocean() as ocean:
        result = ocean.db.execute(
            CLIENT_ID_QUERY,
            (client_id,),
        )
        if result and len(result) > 0:
            # Return the agent_trace table id (the UUID from agent_traces.id)
            return [
                (trace.get("agent_trace_table_id"), AgentTrace.model_validate(trace))
                for trace in result
            ]
        return []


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


def insert_task(task: Task) -> str:
    """Insert task and return task_id."""
    task_dict = model_to_dict(task)

    with Ocean() as ocean:
        # Check if task already exists
        existing = ocean.db.execute(
            "SELECT task_id FROM tasks WHERE task_id = %s", (task_dict["task_id"],)
        )
        if existing and len(existing) > 0:
            return existing[0]["task_id"]

        result = ocean.db.execute(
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
        return (
            result[0]["task_id"] if result and len(result) > 0 else task_dict["task_id"]
        )


def trace_already_exists(trace_id: str) -> bool:
    """Check if a trace with the given trace_id already exists."""
    with Ocean() as ocean:
        result = ocean.db.execute(
            "SELECT COUNT(*) FROM agent_traces WHERE trace_id = %s", (trace_id,)
        )
        count = result[0]["count"] if result and len(result) > 0 else 0
        return count > 0
