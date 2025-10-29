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
"""


def construct_client_id(benchmark_run_id: str, task_id: str, trial_number: int) -> str:
    return f"{benchmark_run_id}:{task_id}_run_{trial_number}"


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
