"""Verification operation functions for managing verification CRUD.

This module provides functions for verification-related database operations.

NAMING CLARIFICATION:
=====================
- execution_id = executions.id (the execution's database UUID primary key)
- agent_trace_ids = agent_traces.id[] (array of foreign keys in executions table)
- agent_trace.trace_id = Ocean/LangGraph application trace identifier

Note: The verification_results table has a 'trace_id' column which is actually
a foreign key to executions.id (the execution). This is legacy database naming that
we maintain for backward compatibility, but we use execution_id in function params.
"""

import json
from typing import Any, Dict, List

from fundamental_ocean.db.helpers import agent_trace_operations


def create_verifications(
    db, execution_id: str, verifications: List[Any], execution: Any
) -> List[str]:
    """Create verifications linked to an execution.

    Args:
        db: Database instance
        execution_id: The execution ID (database UUID from executions.id)
        verifications: List of VerificationResult model instances
        execution: The parent execution model

    Returns:
        List of verification IDs that were created

    Raises:
        Exception: If verification creation fails
    """
    verification_ids = []

    for verification in verifications:
        # Handle verifier_trace if present (must get it before model_dump converts it to dict)
        verifier_trace_id = None
        if hasattr(verification, "verifier_trace") and verification.verifier_trace:
            # Insert verifier trace into agent_traces table and get its UUID
            verifier_trace_id, _ = agent_trace_operations.insert_agent_trace(
                db, verification.verifier_trace
            )

        # Convert VerificationResult model to dict
        v_data = verification.model_dump(exclude_unset=True)

        # Remove verifier_trace from data since it was already handled
        v_data.pop("verifier_trace", None)

        # Set trace_id to reference this execution (required foreign key)
        # Note: verification_results.trace_id is a FK to executions.id
        v_data["trace_id"] = execution_id

        # Ensure required fields are present
        if "task_id" not in v_data and hasattr(execution, "task_id"):
            v_data["task_id"] = execution.task_id
        if "benchmark_run_id" not in v_data and hasattr(execution, "benchmark_run_id"):
            v_data["benchmark_run_id"] = execution.benchmark_run_id

        v_query = """
            INSERT INTO verification_results (
                verification_id, trace_id, task_id, benchmark_run_id,
                type, score, reason, output_files, verifier_trace_id,
                started_at, ended_at, duration_ms, metadata
            )
            VALUES (
                %(verification_id)s, %(trace_id)s, %(task_id)s, %(benchmark_run_id)s,
                %(type)s, %(score)s, %(reason)s, %(output_files)s, %(verifier_trace_id)s,
                %(started_at)s, %(ended_at)s, %(duration_ms)s, %(metadata)s
            )
        """

        # Handle optional fields with defaults
        for field in [
            "output_files",
            "metadata",
            "reason",
            "started_at",
            "ended_at",
            "duration_ms",
        ]:
            if field not in v_data:
                v_data[field] = None

        # Set verifier_trace_id
        v_data["verifier_trace_id"] = verifier_trace_id

        # Convert metadata dict to JSON string for JSONB column
        if v_data.get("metadata") and isinstance(v_data["metadata"], dict):
            v_data["metadata"] = json.dumps(v_data["metadata"])

        db.execute(v_query, v_data)
        verification_ids.append(v_data["verification_id"])

    return verification_ids


def delete_verifications(db, execution_id: str) -> None:
    """Delete all verifications for an execution.

    Args:
        db: Database instance
        execution_id: The execution ID (database UUID from executions.id)
    """
    delete_query = "DELETE FROM verification_results WHERE trace_id = %(execution_id)s"
    db.execute(delete_query, {"execution_id": execution_id})


def fetch_verifications(db, execution_id: str) -> List[Dict[str, Any]]:
    """Fetch all verifications for an execution.

    Args:
        db: Database instance
        execution_id: The execution ID (database UUID from executions.id)

    Returns:
        List of verification dictionaries
    """
    query = """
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

    return db.execute(query, (execution_id,))


def replace_verifications(
    db, execution_id: str, verifications: List[Any], execution_data: Dict[str, Any]
) -> List[str]:
    """Replace all verifications for an execution.

    This performs a delete-then-insert operation within the
    calling transaction context.

    Args:
        db: Database instance
        execution_id: The execution ID (database UUID from executions.id)
        verifications: List of new VerificationResult model instances
        execution_data: Dict with task_id and benchmark_run_id for inheritance

    Returns:
        List of verification IDs that were created (replaces old ones)
    """
    # Delete existing verifications
    delete_verifications(db, execution_id)

    # Insert new verifications and return their IDs
    return append_verifications(db, execution_id, verifications, execution_data)


def append_verifications(
    db, execution_id: str, verifications: List[Any], execution_data: Dict[str, Any]
) -> List[str]:
    """Append verifications to an execution without removing existing ones.

    Args:
        db: Database instance
        execution_id: The execution ID (database UUID from executions.id)
        verifications: List of VerificationResult model instances to append
        execution_data: Dict with task_id and benchmark_run_id for inheritance

    Returns:
        List of verification IDs that were appended
    """
    verification_ids = []

    for verification in verifications:
        # Handle verifier_trace if present (must get it before model_dump converts it to dict)
        verifier_trace_id = None
        if hasattr(verification, "verifier_trace") and verification.verifier_trace:
            # Insert verifier trace into agent_traces table and get its UUID
            verifier_trace_id, _ = agent_trace_operations.insert_agent_trace(
                db, verification.verifier_trace
            )

        # Convert VerificationResult model to dict
        v_data = verification.model_dump(exclude_unset=True)

        # Remove verifier_trace from data since it was already handled
        v_data.pop("verifier_trace", None)

        # Note: trace_id in verification_results table is a foreign key to executions.id (the execution)
        v_data["trace_id"] = execution_id

        # Ensure required fields are present from execution
        if "task_id" not in v_data and execution_data.get("task_id"):
            v_data["task_id"] = execution_data["task_id"]
        if "benchmark_run_id" not in v_data and execution_data.get("benchmark_run_id"):
            v_data["benchmark_run_id"] = execution_data["benchmark_run_id"]

        v_query = """
            INSERT INTO verification_results (
                verification_id, trace_id, task_id, benchmark_run_id,
                type, score, reason, output_files, verifier_trace_id,
                started_at, ended_at, duration_ms, metadata
            )
            VALUES (
                %(verification_id)s, %(trace_id)s, %(task_id)s, %(benchmark_run_id)s,
                %(type)s, %(score)s, %(reason)s, %(output_files)s, %(verifier_trace_id)s,
                %(started_at)s, %(ended_at)s, %(duration_ms)s, %(metadata)s
            )
        """

        # Handle optional fields with defaults
        for field in [
            "output_files",
            "metadata",
            "reason",
            "started_at",
            "ended_at",
            "duration_ms",
        ]:
            if field not in v_data:
                v_data[field] = None

        # Set verifier_trace_id
        v_data["verifier_trace_id"] = verifier_trace_id

        # Convert metadata dict to JSON string for JSONB column
        if v_data.get("metadata") and isinstance(v_data["metadata"], dict):
            v_data["metadata"] = json.dumps(v_data["metadata"])

        db.execute(v_query, v_data)
        verification_ids.append(v_data["verification_id"])

    return verification_ids
