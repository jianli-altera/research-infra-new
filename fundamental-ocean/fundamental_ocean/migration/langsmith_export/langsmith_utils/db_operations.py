#!/usr/bin/env python3
"""
Database operations for saving LangSmith traces.

This module handles saving AgentTrace and BenchmarkExecution objects to the database.
"""

import logging
from typing import Dict, List, Tuple

from fundamental_ocean import Ocean
from fundamental_ocean.db.helpers import agent_trace_operations
from fundamental_ocean.migration.langsmith_export.langsmith_utils.trace_builder import (
    build_agent_trace,
)
from fundamental_ocean.migration.utils import (
    trace_already_exists,
)

logger = logging.getLogger(__name__)


def save_agent_traces_only(
    threads: Dict[str, List[Dict]],
) -> Tuple[Dict[str, int], Dict[str, List[str]]]:
    """
    Save ONLY AgentTrace objects to the database without creating executions.

    This is useful when you want to link traces to existing executions rather than
    creating new dummy executions.

    Args:
        threads: Dictionary mapping trace_id to list of run dictionaries

    Returns:
        Tuple of:
        - Dictionary with counts: {"success": int, "failed": int, "skipped": int}
        - Dictionary mapping client_id to list of agent_trace_ids (supports multiple traces per client_id)
    """
    success_count = 0
    failure_count = 0
    skipped_count = 0
    client_id_to_agent_trace_ids = {}

    print(
        f"\n💾 Saving {len(threads)} agent traces to database (without executions)..."
    )

    with Ocean() as ocean:
        for trace_id, thread_runs in threads.items():
            try:
                # Check if already exists
                if trace_already_exists(trace_id):
                    logger.info(f"Trace {trace_id} already exists, skipping")
                    skipped_count += 1
                    # Still add to mapping if we can find it in DB
                    client_id = _extract_client_id(thread_runs)
                    if client_id:
                        # Query to get existing agent_trace_id
                        result = ocean.db.execute(
                            "SELECT id FROM agent_traces WHERE trace_id = %s",
                            (trace_id,),
                        )
                        if result and len(result) > 0:
                            # Append to list (may have multiple traces for same client_id)
                            if client_id not in client_id_to_agent_trace_ids:
                                client_id_to_agent_trace_ids[client_id] = []
                            client_id_to_agent_trace_ids[client_id].append(
                                result[0]["id"]
                            )
                    continue

                # Build and save ONLY the agent trace
                agent_trace = build_agent_trace(trace_id, thread_runs)
                agent_trace_id, _ = agent_trace_operations.insert_agent_trace(
                    ocean.db, agent_trace
                )

                logger.info(f"Saved agent trace {trace_id} with ID {agent_trace_id}")
                success_count += 1

                # Extract client_id from metadata and store mapping
                client_id = _extract_client_id(thread_runs)
                if client_id:
                    # Append to list (may have multiple traces for same client_id)
                    if client_id not in client_id_to_agent_trace_ids:
                        client_id_to_agent_trace_ids[client_id] = []
                    client_id_to_agent_trace_ids[client_id].append(agent_trace_id)
                    logger.info(
                        f"Mapped client_id {client_id} to agent_trace_id {agent_trace_id} "
                        f"(total: {len(client_id_to_agent_trace_ids[client_id])} traces)"
                    )

            except Exception as e:
                logger.error(f"Failed to save trace {trace_id}: {e}")
                failure_count += 1

    # Print summary
    print(f"✅ Saved: {success_count}")
    if skipped_count:
        print(f"⏭️  Skipped (already exist): {skipped_count}")
    if failure_count:
        print(f"❌ Failed: {failure_count}")

    return {
        "success": success_count,
        "failed": failure_count,
        "skipped": skipped_count,
    }, client_id_to_agent_trace_ids


def _extract_client_id(thread_runs: List[Dict]) -> str | None:
    """
    Extract client_id from thread run metadata.

    Args:
        thread_runs: List of run dictionaries for this thread

    Returns:
        client_id if found, None otherwise
    """
    for run in thread_runs:
        if run.get("metadata") and run["metadata"].get("client_id"):
            return run["metadata"]["client_id"]
    return None
