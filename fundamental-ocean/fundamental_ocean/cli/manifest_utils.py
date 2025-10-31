"""Utilities for creating manifest entries from query results."""

import hashlib
from typing import Any, Dict, List, Union

from fundamental_ocean.models import (
    BenchmarkExecutionResponse,
    TaskResponse,
    UserExecutionResponse,
    VerificationResultResponse,
)
from fundamental_ocean.processing.manifest import ManifestEntry


def create_entries_from_executions(
    results: List[Union[BenchmarkExecutionResponse, UserExecutionResponse]],
) -> List[ManifestEntry]:
    """Convert execution query results to manifest entries.

    Args:
        results: List of typed execution results (BenchmarkExecutionResponse or UserExecutionResponse)

    Returns:
        List of ManifestEntry objects with proper metadata

    Uses agent_traces.trace_id (TEXT) as the key for retrieval.
    """
    entries = []

    for execution in results:
        # Get agent trace ID from the typed model (use first trace if multiple exist)
        if not execution.agent_traces or len(execution.agent_traces) == 0:
            continue

        first_trace = execution.agent_traces[0]
        if not first_trace.trace_id:
            continue

        agent_trace_id = first_trace.trace_id
        uri = f"db://traces/{agent_trace_id}"

        # Extract key metadata from typed model
        meta = {
            "agent_trace_id": agent_trace_id,  # The TEXT trace_id from agent_traces
            "agent_name": first_trace.agent_name,
            "model": first_trace.model,
            "code_execution_environment": execution.code_execution_environment,
            "duration_ms": execution.duration_ms,
            "source": execution.source,
        }

        # Add type-specific fields
        if isinstance(execution, BenchmarkExecutionResponse):
            meta.update(
                {
                    "task_id": execution.task_id,
                    "benchmark_run_id": execution.benchmark_run_id,
                    "avg_verification_score": execution.avg_verification_score,
                    "verification_count": execution.verification_count,
                }
            )
        # UserExecutionResponse doesn't have task_id or benchmark_run_id fields

        # Remove None values
        meta = {k: v for k, v in meta.items() if v is not None}

        entry = ManifestEntry(
            uri=uri,
            sha256=hashlib.sha256(execution.model_dump_json().encode()).hexdigest(),
            bytes=0,  # Placeholder
            meta=meta,
        )
        entries.append(entry)

    return entries


def create_entries_from_tasks(results: List[TaskResponse]) -> List[ManifestEntry]:
    """Convert task query results to manifest entries.

    Args:
        results: List of TaskResponse objects

    Returns:
        List of ManifestEntry objects with proper metadata
    """
    entries = []

    for task in results:
        if not task.task_id:
            continue

        uri = f"db://tasks/{task.task_id}"

        meta = {
            "task_id": task.task_id,
            "user_query": task.user_query,
            "initial_files": task.initial_files,
            "reference_files": task.reference_data_files,
            "source": task.source,
            "tags": task.tags,
        }

        meta = {k: v for k, v in meta.items() if v is not None}

        entry = ManifestEntry(
            uri=uri,
            sha256=hashlib.sha256(task.model_dump_json().encode()).hexdigest(),
            bytes=0,
            meta=meta,
        )
        entries.append(entry)

    return entries


def create_entries_from_verifications(
    results: List[VerificationResultResponse],
) -> List[ManifestEntry]:
    """Convert verification query results to manifest entries.

    Args:
        results: List of VerificationResultResponse objects

    Returns:
        List of ManifestEntry objects with proper metadata
    """
    entries = []

    for verification in results:
        if not verification.verification_id:
            continue

        uri = f"db://verifications/{verification.verification_id}"

        meta = {
            "verification_id": verification.verification_id,
            "trace_id": verification.trace_id,
            "task_id": verification.task_id,
            "benchmark_run_id": verification.benchmark_run_id,
            "score": verification.score,
            "verification_type": verification.type,  # Note: field name is 'type' in model
        }

        meta = {k: v for k, v in meta.items() if v is not None}

        entry = ManifestEntry(
            uri=uri,
            sha256=hashlib.sha256(verification.model_dump_json().encode()).hexdigest(),
            bytes=0,
            meta=meta,
        )
        entries.append(entry)

    return entries


def create_entries_from_raw(results: List[Dict[str, Any]]) -> List[ManifestEntry]:
    """Convert raw query results to manifest entries."""
    entries = []

    for row in results:
        # Try to detect entity type from ID fields
        if "trace_id" in row:
            uri = f"db://traces/{row['trace_id']}"
        elif "task_id" in row and "verification_id" not in row:
            uri = f"db://tasks/{row['task_id']}"
        elif "verification_id" in row:
            uri = f"db://verifications/{row['verification_id']}"
        else:
            # Generic fallback - use first ID field found
            for key, value in row.items():
                if key.endswith("_id") and value:
                    uri = f"db://raw/{value}"
                    break
            else:
                continue  # Skip if no ID found

        # Include all fields as metadata
        meta = {k: v for k, v in row.items() if v is not None}

        entry = ManifestEntry(
            uri=uri,
            sha256=hashlib.sha256(str(row).encode()).hexdigest(),
            bytes=0,
            meta=meta,
        )
        entries.append(entry)

    return entries
