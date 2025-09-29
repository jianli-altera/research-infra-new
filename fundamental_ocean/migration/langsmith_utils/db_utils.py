#!/usr/bin/env python3
"""
Database utilities for saving LangSmith traces to PostgreSQL.
Simple functions that can be used universally without classes.
"""

import json
import psycopg2
from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID
from fundamental_ocean.models.models import AgentTrace, BenchmarkExecution
from fundamental_ocean.cli.config import get_database_url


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


def extract_message_history(thread_runs: List[Dict]) -> List[Dict]:
    """Extract message_history from the 'agent' node's outputs.messages."""
    for run in thread_runs:
        if run.get("node_name") == "agent" and run.get("outputs"):
            messages = run["outputs"].get("messages", [])
            if messages:
                print(f"  📝 Extracted {len(messages)} messages from agent node")
                return messages

    print("  ⚠️ No messages found in agent node, using empty list")
    return []


def extract_model_info(thread_runs: List[Dict]) -> str:
    """Extract model information from runs."""
    # Look for model info in inputs or metadata
    for run in thread_runs:
        if run.get("inputs"):
            # Check if model is specified in inputs
            if "model" in run["inputs"]:
                return run["inputs"]["model"]

        # Could also check metadata if model info is stored there
        if run.get("metadata") and "model" in run.get("metadata", {}):
            return run["metadata"]["model"]

    # Default fallback - common LangSmith model
    return "claude-3-5-sonnet-20241022"


def extract_tools_info(thread_runs: List[Dict]) -> Optional[Dict]:
    """Extract tools information from runs."""
    tools = {}
    for run in thread_runs:
        if run.get("node_name") == "tools" and run.get("inputs"):
            # Aggregate tool calls/inputs
            tools.update(run["inputs"])
        elif run.get("inputs") and "tools" in run.get("inputs", {}):
            tools.update(run["inputs"]["tools"])

    return tools if tools else None


def calculate_duration_ms(thread_runs: List[Dict]) -> Optional[float]:
    """Calculate duration from start/end times of runs."""
    start_times = []
    end_times = []

    for run in thread_runs:
        if run.get("start_time"):
            try:
                start_times.append(
                    datetime.fromisoformat(run["start_time"].replace("Z", "+00:00"))
                )
            except:
                pass
        if run.get("end_time"):
            try:
                end_times.append(
                    datetime.fromisoformat(run["end_time"].replace("Z", "+00:00"))
                )
            except:
                pass

    if start_times and end_times:
        earliest_start = min(start_times)
        latest_end = max(end_times)
        duration = (latest_end - earliest_start).total_seconds() * 1000
        return duration

    return None


def create_agent_trace(trace_id: str, thread_runs: List[Dict]) -> AgentTrace:
    """Create AgentTrace object from thread runs."""
    agent_trace = AgentTrace()
    agent_trace.agent_name = "longcut"
    agent_trace.trace_id = trace_id
    agent_trace.message_history = sanitize_for_json(
        extract_message_history(thread_runs)
    )
    agent_trace.model = extract_model_info(thread_runs)
    agent_trace.tools = sanitize_for_json(extract_tools_info(thread_runs))

    # Store the full LangSmith trace in langgraph_trace field
    # Sanitize the data to convert UUIDs to strings
    sanitized_runs = sanitize_for_json(thread_runs)
    agent_trace.langgraph_trace = {
        "trace_id": trace_id,
        "runs": sanitized_runs,
        "source": "langsmith",
        "extracted_at": datetime.utcnow().isoformat(),
    }

    return agent_trace


def create_execution_trace(
    trace_id: str, thread_runs: List[Dict]
) -> BenchmarkExecution:
    """Create BenchmarkExecution object from thread runs."""
    execution = BenchmarkExecution()
    execution.agent_trace = None  # Will be linked by agent_trace_id
    execution.source = "user"
    execution.code_execution_environment = "excel"
    execution.duration_ms = calculate_duration_ms(thread_runs)

    # Extract timing info
    start_times = [
        run.get("start_time") for run in thread_runs if run.get("start_time")
    ]
    end_times = [run.get("end_time") for run in thread_runs if run.get("end_time")]

    if start_times:
        execution.started_at = min(t for t in start_times if t is not None)
    if end_times:
        execution.ended_at = max(t for t in end_times if t is not None)

    # Aggregate metadata from all runs
    metadata = {
        "langsmith_trace_id": trace_id,
        "total_runs": len(thread_runs),
        "node_types": list(set(run.get("node_name", "") for run in thread_runs)),
        "run_ids": [run.get("run_id") for run in thread_runs if run.get("run_id")],
    }

    # Add any session or parent info
    for run in thread_runs:
        if run.get("session_id"):
            metadata["session_id"] = run["session_id"]
            break

    execution.metadata = metadata

    return execution


def model_to_dict(obj) -> Dict[str, Any]:
    """Convert model object to dictionary, handling UUID conversion."""
    result = {}
    for key in dir(obj):
        if not key.startswith("_") and not callable(getattr(obj, key)):
            value = getattr(obj, key)
            # Use the sanitize function to handle all nested UUIDs
            result[key] = sanitize_for_json(value)
    return result


def insert_agent_trace(conn, agent_trace: AgentTrace) -> str:
    """Insert agent trace and return UUID."""
    trace_dict = model_to_dict(agent_trace)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO agent_traces (agent_name, trace_id, message_history, tools, model, langgraph_trace)
            VALUES (%(agent_name)s, %(trace_id)s, %(message_history)s, %(tools)s, %(model)s, %(langgraph_trace)s)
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
                "langgraph_trace": json.dumps(trace_dict.get("langgraph_trace"))
                if trace_dict.get("langgraph_trace")
                else None,
            },
        )
        return str(cur.fetchone()[0])


def insert_execution_trace(
    conn, execution: BenchmarkExecution, agent_trace_uuid: str
) -> str:
    """Insert execution trace and return UUID."""
    execution_dict = model_to_dict(execution)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO traces (
                trace_type, agent_trace_id, output_files, code_execution_environment,
                started_at, ended_at, duration_ms, metadata, execution_context,
                source
            )
            VALUES (
                %(trace_type)s, %(agent_trace_id)s, %(output_files)s, 
                %(code_execution_environment)s, %(started_at)s, %(ended_at)s,
                %(duration_ms)s, %(metadata)s, %(execution_context)s,
                %(source)s
            )
            RETURNING id
        """,
            {
                "trace_type": "user",  # LangSmith traces are user traces
                "agent_trace_id": str(agent_trace_uuid),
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
                "source": execution_dict["source"],
            },
        )
        return str(cur.fetchone()[0])


def trace_already_exists(conn, trace_id: str) -> bool:
    """Check if a trace with this ID already exists."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) FROM agent_traces WHERE trace_id = %s", (trace_id,)
        )
        count = cur.fetchone()[0]
        return count > 0


def save_thread_to_db(conn, trace_id: str, thread_runs: List[Dict]) -> bool:
    """Save a complete thread to the database."""
    try:
        # Check if already exists
        if trace_already_exists(conn, trace_id):
            print(f"  ⏭️  Trace {trace_id} already exists, skipping")
            return True

        # Create and insert agent trace
        agent_trace = create_agent_trace(trace_id, thread_runs)
        agent_trace_uuid = insert_agent_trace(conn, agent_trace)
        print(f"  ✅ Inserted agent trace: {agent_trace_uuid}")

        # Create and insert execution trace
        execution = create_execution_trace(trace_id, thread_runs)
        trace_uuid = insert_execution_trace(conn, execution, agent_trace_uuid)
        print(f"  ✅ Inserted execution trace: {trace_uuid}")

        conn.commit()
        return True

    except Exception as e:
        conn.rollback()
        print(f"  ❌ Error saving trace {trace_id}: {e}")
        return False


def save_threads_to_db(
    threads: Dict[str, List[Dict]], connection_string: Optional[str] = None
) -> Dict[str, int]:
    """Save multiple threads to database using a simple function interface."""
    conn_string = connection_string or get_database_url()
    conn = None

    try:
        conn = psycopg2.connect(conn_string)
        conn.autocommit = False
        print("✅ Connected to PostgreSQL")

        stats = {"successful": 0, "failed": 0, "skipped": 0}
        print(f"💾 Saving {len(threads)} threads to database...")

        for trace_id, thread_runs in threads.items():
            print(f"📝 Processing trace: {trace_id}")

            if save_thread_to_db(conn, trace_id, thread_runs):
                if trace_already_exists(conn, trace_id):
                    stats["skipped"] += 1
                else:
                    stats["successful"] += 1
            else:
                stats["failed"] += 1

        print("\n📊 Database save results:")
        print(f"  ✅ Successful: {stats['successful']}")
        print(f"  ⏭️  Skipped (existing): {stats['skipped']}")
        print(f"  ❌ Failed: {stats['failed']}")

        return stats

    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return {"successful": 0, "failed": len(threads), "skipped": 0}
    finally:
        if conn:
            conn.close()
            print("Disconnected from PostgreSQL")
