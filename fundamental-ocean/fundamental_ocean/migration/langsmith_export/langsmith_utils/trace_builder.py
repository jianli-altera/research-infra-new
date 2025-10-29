#!/usr/bin/env python3
"""
Build AgentTrace and UserExecution objects from thread runs.

This module creates the database models from processed LangSmith data.
"""

import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional

from fundamental_ocean.db.utils import get_tools_from_repodata
from fundamental_ocean.migration.utils import sanitize_for_json
from fundamental_ocean.models import AgentTrace, UserExecution

logger = logging.getLogger(__name__)


def build_agent_trace(trace_id: str, thread_runs: List[Dict]) -> AgentTrace:
    """
    Create an AgentTrace object from thread runs.

    Extracts:
    - Message history from agent node outputs
    - System message from ChatAnthropic inputs
    - Model information
    - Tools from repodata (if commit_id available)

    Args:
        trace_id: Unique trace identifier
        thread_runs: List of run dictionaries for this thread

    Returns:
        AgentTrace object ready to be saved
    """
    # Extract message history
    message_history = _extract_message_history(thread_runs)
    logger.info(f"Extracted {len(message_history)} messages from trace {trace_id}")

    # Get commit ID for tools lookup
    commit_id = _extract_commit_id(thread_runs)

    # Get tools from repodata
    tools_data = None
    if commit_id:
        tools_data = get_tools_from_repodata("lyfegame/longcut", commit_id)
        if tools_data:
            logger.info(f"Loaded {len(tools_data)} tools for commit {commit_id}")

    # Create and return AgentTrace
    return AgentTrace(
        agent_name="langsmith",
        trace_id=trace_id,
        message_history=sanitize_for_json(message_history),
        model=_extract_model_info(thread_runs),
        tools=sanitize_for_json(tools_data) if tools_data else None,
        langgraph_trace=sanitize_for_json(
            {
                "trace_id": trace_id,
                "runs": thread_runs,
                "source": "langsmith",
                "extracted_at": datetime.now(timezone.utc).isoformat(),
            }
        ),
    )


def build_execution(trace_id: str, thread_runs: List[Dict]) -> UserExecution:
    """
    Create a UserExecution object from thread runs.

    Extracts:
    - Duration and timing information
    - Metadata (client_id, session_id, etc.)
    - Execution context

    Args:
        trace_id: Unique trace identifier
        thread_runs: List of run dictionaries for this thread

    Returns:
        UserExecution object ready to be saved
    """
    duration_ms, started_at, ended_at = _calculate_timing(thread_runs)
    execution = UserExecution(
        code_execution_environment="excel",
        initial_files=[],
        duration_ms=duration_ms,
        started_at=started_at,
        ended_at=ended_at,
        metadata=sanitize_for_json(_extract_metadata(trace_id, thread_runs)),
        execution_context={"agent_commit_id": _extract_commit_id(thread_runs)},
    )

    return execution


def _extract_message_history(thread_runs: List[Dict]) -> List[Dict]:
    """
    Extract message history from thread runs.

    Combines:
    - System message from ChatAnthropic inputs
    - Agent messages from agent node outputs
    """
    system_message = None
    agent_messages = []

    for run in thread_runs:
        # Extract agent messages from agent node
        if run.get("node_name") == "agent" and run.get("outputs"):
            messages = run["outputs"].get("messages", [])
            if messages and not agent_messages:
                agent_messages = messages

        # Extract system message from ChatAnthropic node
        if run.get("node_name") == "ChatAnthropic" and run.get("inputs"):
            input_messages = run["inputs"].get("messages", [])

            # Handle nested lists
            if (
                isinstance(input_messages, list)
                and input_messages
                and isinstance(input_messages[0], list)
            ):
                input_messages = input_messages[0]

            # Find system message
            for msg in input_messages:
                if msg.get("kwargs", {}).get("type") == "system":
                    system_message = msg.get("kwargs", {})
                    break

    # Combine system and agent messages
    messages = []
    if system_message:
        messages.append(system_message)
    if agent_messages:
        messages.extend(agent_messages)

    return messages


def _extract_model_info(thread_runs: List[Dict]) -> str:
    """
    Extract model name from thread runs.

    Looks for model in:
    1. Run inputs
    2. Message metadata

    Returns default model if not found.
    """
    for run in thread_runs:
        if run.get("inputs"):
            # Direct model field
            if "model" in run["inputs"]:
                return run["inputs"]["model"]

            # Model in message metadata
            messages = run["inputs"].get("messages", [])
            for msg in messages:
                if isinstance(msg, dict):
                    model_id = msg.get("additional_kwargs", {}).get("model_id")
                    if model_id:
                        return model_id

    # Default model
    return "claude-sonnet-4-5-20250929"


def _extract_commit_id(thread_runs: List[Dict]) -> Optional[str]:
    """Extract git commit ID from thread metadata."""
    for run in thread_runs:
        commit_id = run.get("metadata", {}).get("git_commit")
        if commit_id:
            return commit_id
    return None


def _calculate_timing(
    thread_runs: List[Dict],
) -> tuple[Optional[float], Optional[str], Optional[str]]:
    """
    Calculate duration and timing from thread runs.

    Returns:
        Tuple of (duration_ms, started_at, ended_at)
    """
    if not thread_runs:
        return None, None, None

    # Find earliest start and latest end
    start_times = [r["start_time"] for r in thread_runs if r.get("start_time")]
    end_times = [r["end_time"] for r in thread_runs if r.get("end_time")]

    if not start_times or not end_times:
        return None, None, None

    earliest_start = min(start_times)
    latest_end = max(end_times)

    # Calculate duration
    try:
        start_dt = datetime.fromisoformat(earliest_start.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(latest_end.replace("Z", "+00:00"))
        duration_seconds = (end_dt - start_dt).total_seconds()
        duration_ms = duration_seconds * 1000
    except Exception:
        duration_ms = None

    return duration_ms, earliest_start, latest_end


def _extract_metadata(trace_id: str, thread_runs: List[Dict]) -> Dict:
    """
    Extract and combine metadata from thread runs.

    Includes:
    - All run metadata fields
    - Session ID
    - LangSmith-specific info (trace_id, run_ids, node types)
    """
    metadata = {}

    # Collect metadata from all runs
    for run in thread_runs:
        if run.get("metadata"):
            metadata.update(run["metadata"])

    # Add session_id if found
    for run in thread_runs:
        if run.get("session_id"):
            metadata["session_id"] = run["session_id"]
            break

    # Add LangSmith-specific metadata
    metadata["langsmith_trace_id"] = trace_id
    metadata["total_runs"] = len(thread_runs)
    metadata["node_types"] = list(
        set(run.get("node_name", "unknown") for run in thread_runs)
    )
    metadata["run_ids"] = [run["run_id"] for run in thread_runs if run.get("run_id")]

    return metadata
