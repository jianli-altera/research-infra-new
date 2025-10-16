#!/usr/bin/env python3
"""
LangSmith-specific helper functions for processing traces.
"""

import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional

import psycopg2

from fundamental_ocean.config import get_database_url
from fundamental_ocean.db.utils import get_tools_from_repodata
from fundamental_ocean.migration.utils.db_utils import (
    insert_agent_trace,
    insert_user_execution_trace,
    sanitize_for_json,
    trace_already_exists,
)
from fundamental_ocean.models import AgentTrace, BaseExecution

logger = logging.getLogger(__name__)


def extract_message_history(thread_runs: List[Dict]) -> List[Dict]:
    """Extract message_history from the 'agent' node's outputs.messages."""
    system_message = None
    agent_messages = []
    for run in thread_runs:
        if run.get("node_name") == "agent" and run.get("outputs"):
            messages = run["outputs"].get("messages", [])
            if messages:
                print(f"  📝 Extracted {len(messages)} messages from agent node")
                if not agent_messages:
                    agent_messages = messages
                else:
                    print("  ⚠️ Multiple agent messages found, using first list")
        if run.get("node_name") == "ChatAnthropic" and run.get("inputs"):
            input_messages = run["inputs"].get("messages", [])
            if (
                isinstance(input_messages, list)
                and input_messages
                and isinstance(input_messages[0], list)
            ):
                input_messages = input_messages[0]
            for message in input_messages:
                if message.get("kwargs", {}).get("type") == "system":
                    if not system_message:
                        system_message = message.get("kwargs", {})
                        print(
                            "  📝 Extracted system messages with the following keys: ",
                            system_message.keys(),
                        )

    messages = []
    if system_message:
        messages.append(system_message)
    else:
        print("  ⚠️ No system message found, using empty list")
    if agent_messages:
        messages.extend(agent_messages)
    else:
        print("  ⚠️ No agent messages found, using empty list")

    return messages


def extract_model_info(thread_runs: List[Dict]) -> str:
    """Extract model information from runs."""
    # Look for model info in inputs or metadata
    for run in thread_runs:
        if run.get("inputs"):
            # Check if model is specified in inputs
            if "model" in run["inputs"]:
                return run["inputs"]["model"]

            # Check in messages
            messages = run["inputs"].get("messages", [])
            for msg in messages:
                if isinstance(msg, dict) and msg.get("additional_kwargs", {}).get(
                    "model_id"
                ):
                    return msg["additional_kwargs"]["model_id"]

    # Default to a known model if not found
    return "claude-sonnet-4-5-20250929"


def calculate_duration_and_times(
    thread_runs: List[Dict],
) -> tuple[Optional[float], Optional[str], Optional[str]]:
    """Calculate total duration in milliseconds and return start/end times from thread runs.

    Returns:
        tuple of (duration_ms, started_at, ended_at)
    """
    if not thread_runs:
        return None, None, None

    # Find earliest start and latest end times
    start_times = []
    end_times = []

    for run in thread_runs:
        if run.get("start_time"):
            start_times.append(run["start_time"])
        if run.get("end_time"):
            end_times.append(run["end_time"])

    if not start_times or not end_times:
        return None, None, None

    # Get earliest start and latest end times
    earliest_start = min(start_times)
    latest_end = max(end_times)

    # Parse ISO format strings to calculate duration
    try:
        start_dt = datetime.fromisoformat(earliest_start.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(latest_end.replace("Z", "+00:00"))
        duration_seconds = (end_dt - start_dt).total_seconds()
        duration_ms = duration_seconds * 1000  # Convert to milliseconds
    except Exception:
        duration_ms = None

    return duration_ms, earliest_start, latest_end


def create_agent_trace(trace_id: str, thread_runs: List[Dict]) -> AgentTrace:
    """Create AgentTrace from thread runs with full langgraph_trace data."""
    # Extract tools if available
    tools = {}
    commit_id = None
    for run in thread_runs:
        if run["metadata"].get("git_commit"):
            commit_id = run["metadata"]["git_commit"]

    message_history = extract_message_history(thread_runs)
    logger.info(f"  📝 Extracted {len(message_history)} messages from agent node")
    agent_trace = AgentTrace(
        agent_name="longcut",
        trace_id=trace_id,
        message_history=sanitize_for_json(message_history),
        model=extract_model_info(thread_runs),
        tools=sanitize_for_json(get_tools_from_repodata("lyfegame/longcut", commit_id)),
        langgraph_trace=sanitize_for_json(
            {
                "trace_id": trace_id,
                "runs": thread_runs,
                "source": "langsmith",
                "extracted_at": datetime.now(timezone.utc).isoformat(),
            }
        ),
    )

    print(f"  📝 Extracted {len(agent_trace.tools)} tools from repodata")

    return agent_trace


def create_execution_trace(trace_id: str, thread_runs: List[Dict]) -> BaseExecution:
    """Create execution trace from thread runs."""
    execution = BaseExecution()

    # Set default values for user traces
    execution.code_execution_environment = "excel"

    # Calculate duration and get start/end times
    duration_ms, started_at, ended_at = calculate_duration_and_times(thread_runs)
    execution.duration_ms = duration_ms
    execution.started_at = started_at
    execution.ended_at = ended_at

    # Extract metadata
    metadata = {}
    commit_id = None

    for run in thread_runs:
        if run.get("metadata"):
            metadata.update(run["metadata"])
            if run["metadata"].get("git_commit"):
                commit_id = run["metadata"]["git_commit"]

    # Look for session_id in thread runs
    for run in thread_runs:
        if run.get("session_id"):
            metadata["session_id"] = run["session_id"]
            break

    # Add additional metadata about the trace
    metadata["langsmith_trace_id"] = trace_id
    metadata["total_runs"] = len(thread_runs)
    metadata["node_types"] = list(
        set(run.get("node_name", run.get("name", "unknown")) for run in thread_runs)
    )
    metadata["run_ids"] = [
        run.get("run_id") for run in thread_runs if run.get("run_id")
    ]

    # Sanitize metadata to handle any UUID objects
    execution.metadata = sanitize_for_json(metadata)

    execution.execution_context = {"agent_commit_id": commit_id}

    return execution


def save_langsmith_thread_to_db(
    conn,
    trace_id: str,
    thread_runs: List[Dict],
    agent_trace: AgentTrace,
    execution: BaseExecution,
) -> bool:
    """Save a single LangSmith thread to the database."""
    try:
        # Check if trace already exists
        if trace_already_exists(conn, trace_id):
            print(f"  ⏭️  Trace {trace_id} already exists, skipping")
            return True

        agent_trace_uuid = insert_agent_trace(
            conn, agent_trace, agent_trace.langgraph_trace
        )

        # Insert execution trace
        execution_uuid = insert_user_execution_trace(conn, execution, agent_trace_uuid)

        print(f"  ✅ Saved trace {trace_id} with UUID {execution_uuid}")
        return True

    except Exception as e:
        print(f"  ❌ Error saving trace {trace_id}: {e}")
        conn.rollback()
        return False


def save_langsmith_threads_to_db(
    threads: Dict[str, List[Dict]], connection_string: Optional[str] = None
) -> Dict[str, int]:
    """
    Save multiple LangSmith threads to the database.
    Returns a dict with counts of successful and failed saves.
    """

    connection_string = connection_string or get_database_url()

    success_count = 0
    failure_count = 0

    try:
        conn = psycopg2.connect(connection_string)
        conn.autocommit = False

        for trace_id, thread_runs in threads.items():
            # Create agent trace and execution from thread runs
            agent_trace = create_agent_trace(trace_id, thread_runs)
            execution = create_execution_trace(trace_id, thread_runs)

            if save_langsmith_thread_to_db(
                conn, trace_id, thread_runs, agent_trace, execution
            ):
                success_count += 1
                conn.commit()
            else:
                failure_count += 1

        conn.close()

    except Exception as e:
        print(f"❌ Database connection error: {e}")
        failure_count += len(threads) - success_count

    return {"success": success_count, "failed": failure_count}
