"""Utilities for creating manifest entries from query results."""

import hashlib
from typing import List, Dict, Any

from fundamental_ocean.processing.manifest import ManifestEntry


def create_entries_from_executions(
    results: List[Dict[str, Any]],
) -> List[ManifestEntry]:
    """Convert execution query results to manifest entries.

    Uses agent_traces.trace_id (TEXT) as the key for retrieval.
    """
    entries = []

    for row in results:
        # Use agent_trace.trace_id (TEXT), not traces.id (UUID)
        agent_trace = row.get("agent_trace", {})
        agent_trace_id = agent_trace.get("trace_id")

        if not agent_trace_id:
            continue

        uri = f"db://traces/{agent_trace_id}"

        # Extract key metadata
        meta = {
            "agent_trace_id": agent_trace_id,  # The TEXT trace_id from agent_traces
            "task_id": row.get("task_id"),
            "benchmark_run_id": row.get("benchmark_run_id"),
            "agent_name": agent_trace.get("agent_name"),
            "model": agent_trace.get("model"),
            "code_execution_environment": row.get("code_execution_environment"),
            "avg_verification_score": row.get("avg_verification_score"),
            "verification_count": row.get("verification_count"),
            "duration_ms": row.get("duration_ms"),
            "source": row.get("source"),
        }

        # Remove None values
        meta = {k: v for k, v in meta.items() if v is not None}

        entry = ManifestEntry(
            uri=uri,
            sha256=hashlib.sha256(str(row).encode()).hexdigest(),
            bytes=0,  # Placeholder
            meta=meta,
        )
        entries.append(entry)

    return entries


def create_entries_from_tasks(results: List[Dict[str, Any]]) -> List[ManifestEntry]:
    """Convert task query results to manifest entries."""
    entries = []

    for row in results:
        task_id = row.get("task_id")
        if not task_id:
            continue

        uri = f"db://tasks/{task_id}"

        meta = {
            "task_id": task_id,
            "user_query": row.get("user_query"),
            "initial_file": row.get("initial_file"),
            "reference_file": row.get("reference_file"),
            "source": row.get("source"),
            "tags": row.get("tags"),
        }

        meta = {k: v for k, v in meta.items() if v is not None}

        entry = ManifestEntry(
            uri=uri,
            sha256=hashlib.sha256(str(row).encode()).hexdigest(),
            bytes=0,
            meta=meta,
        )
        entries.append(entry)

    return entries


def create_entries_from_verifications(
    results: List[Dict[str, Any]],
) -> List[ManifestEntry]:
    """Convert verification query results to manifest entries."""
    entries = []

    for row in results:
        verification_id = row.get("verification_id")
        if not verification_id:
            continue

        uri = f"db://verifications/{verification_id}"

        meta = {
            "verification_id": verification_id,
            "trace_id": row.get("trace_id"),
            "task_id": row.get("task_id"),
            "benchmark_run_id": row.get("benchmark_run_id"),
            "score": row.get("score"),
            "verification_type": row.get("verification_type"),
        }

        meta = {k: v for k, v in meta.items() if v is not None}

        entry = ManifestEntry(
            uri=uri,
            sha256=hashlib.sha256(str(row).encode()).hexdigest(),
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
