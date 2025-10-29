#!/usr/bin/env python3
"""
Database operations for saving LangSmith traces.

This module handles saving AgentTrace and BenchmarkExecution objects to the database.
"""

import logging
from typing import Dict, List

from fundamental_ocean import Ocean
from fundamental_ocean.migration.utils import (
    trace_already_exists,
)

from .trace_builder import build_agent_trace, build_execution

logger = logging.getLogger(__name__)


def save_threads_to_database(threads: Dict[str, List[Dict]]) -> Dict[str, int]:
    """
    Save conversation threads to the database using Ocean SDK.

    For each thread:
    1. Check if already exists (by trace_id)
    2. Build AgentTrace and BenchmarkExecution objects
    3. Save atomically using Ocean SDK

    Args:
        threads: Dictionary mapping trace_id to list of run dictionaries

    Returns:
        Dictionary with counts: {"success": int, "failed": int, "skipped": int}
    """
    success_count = 0
    failure_count = 0
    skipped_count = 0

    print(f"\n💾 Saving {len(threads)} threads to database...")

    for trace_id, thread_runs in threads.items():
        try:
            # Check if already exists
            if trace_already_exists(trace_id):
                logger.info(f"Trace {trace_id} already exists, skipping")
                skipped_count += 1
                continue

            # Build database objects
            agent_trace = build_agent_trace(trace_id, thread_runs)
            execution = build_execution(trace_id, thread_runs)

            # Save atomically
            execution.agent_trace = agent_trace
            with Ocean() as ocean:
                result = ocean.executions.create(execution)

            logger.info(f"Saved trace {trace_id} as execution {result.id}")
            success_count += 1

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
    }
