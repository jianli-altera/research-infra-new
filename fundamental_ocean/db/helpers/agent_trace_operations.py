"""Agent trace operation functions for managing agent trace CRUD.

This module provides functions for agent trace-related database operations.
"""

import json
from typing import Any, Dict, Optional, Tuple

from fundamental_ocean.models import AgentTrace


def insert_agent_trace(db, agent_trace: AgentTrace) -> Tuple[str, str]:
    """Insert an agent trace and return its database UUID and trace_id.

    Args:
        db: Database instance
        agent_trace: AgentTrace model instance

    Returns:
        Tuple of (database UUID, trace_id) - both as strings

    Raises:
        ValueError: If required fields are missing
        Exception: If insertion fails
    """
    # Convert agent_trace model to dict for database insertion
    agent_trace_data = agent_trace.model_dump(exclude_unset=True)

    # Auto-generate trace_id if not provided (user convenience)
    if "trace_id" not in agent_trace_data or not agent_trace_data["trace_id"]:
        import uuid

        agent_trace_data["trace_id"] = f"trace_{uuid.uuid4().hex[:16]}"

    # Ensure required agent_trace fields are present
    for required_field in ["agent_name", "message_history", "model"]:
        if required_field not in agent_trace_data:
            raise ValueError(
                f"AgentTrace is missing required field '{required_field}'. "
                f"Please provide all required fields when creating an agent trace."
            )

    # Build INSERT query for agent_traces table
    agent_trace_query = """
        INSERT INTO agent_traces (
            agent_name, trace_id, message_history, tools, model, langgraph_trace
        )
        VALUES (
            %(agent_name)s, %(trace_id)s, %(message_history)s, %(tools)s, %(model)s, %(langgraph_trace)s
        )
        RETURNING id
    """

    # Convert message_history and other JSONB fields to JSON strings
    if isinstance(agent_trace_data.get("message_history"), list):
        agent_trace_data["message_history"] = json.dumps(
            agent_trace_data["message_history"]
        )
    if isinstance(agent_trace_data.get("tools"), dict):
        agent_trace_data["tools"] = json.dumps(agent_trace_data["tools"])
    if agent_trace_data.get("langgraph_trace") and not isinstance(
        agent_trace_data["langgraph_trace"], str
    ):
        agent_trace_data["langgraph_trace"] = json.dumps(
            agent_trace_data["langgraph_trace"]
        )

    # Handle optional fields for agent_trace
    for field in ["tools", "langgraph_trace"]:
        if field not in agent_trace_data:
            agent_trace_data[field] = None

    # Execute insert and return the generated UUID and trace_id
    agent_trace_result = db.execute(agent_trace_query, agent_trace_data)
    if not agent_trace_result or len(agent_trace_result) == 0:
        raise Exception("Failed to create agent trace")

    return agent_trace_result[0]["id"], agent_trace_data["trace_id"]

