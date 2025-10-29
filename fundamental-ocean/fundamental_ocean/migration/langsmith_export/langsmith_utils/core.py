#!/usr/bin/env python3
"""
Core function for fetching traces from LangSmith.

This is the main entry point used by external callers.
"""

import json
import os
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from fundamental_ocean.migration.langsmith_export.langsmith_utils.api_client import (
    fetch_runs_in_batches,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.db_operations import (
    save_threads_to_database,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.file_saver import (
    save_threads_to_files,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.thread_builder import (
    build_threads_from_runs,
)
from langsmith import Client


def fetch_traces_from_langsmith(
    client_id_pattern: str | List[str],
    start_time: Optional[datetime | str] = None,
    end_time: Optional[datetime | str] = None,
    project: str = "longcut-benchmark",
    save_to_db: bool = True,
    local_save: bool = False,
    hours_window: int = 2,
) -> Dict[str, List[Dict]]:
    """
    Fetch conversation traces from LangSmith and optionally save them.

    This is the main entry point for fetching LangSmith data. It handles:
    - Time window parsing and validation
    - Filtering by client_id pattern(s)
    - Batched fetching with error filtering
    - Optional database and local file saving

    Args:
        client_id_pattern: String or list of strings to match in client_id metadata.
                          Supports substring matching (e.g., "benchmark-123" will match
                          "test-benchmark-123-v2").
        start_time: Start of time window (datetime or ISO string). If None, fetches all.
        end_time: End of time window (datetime or ISO string). If None but start_time
                 is provided, defaults to start_time + hours_window.
        project: LangSmith project name (default: "longcut-benchmark").
        save_to_db: If True, saves traces to database (default: True).
        local_save: If True, saves traces to local JSON files (default: False).
        hours_window: Hours to add to start_time if end_time not provided (default: 2).

    Returns:
        Dictionary mapping trace_id to list of run dictionaries representing the
        conversation thread.

    Example:
        # Fetch last 2 hours of traces for a specific benchmark
        traces = fetch_traces_from_langsmith(
            client_id_pattern="benchmark-run-123",
            start_time=datetime.now() - timedelta(hours=2),
            save_to_db=True
        )

        # Fetch multiple patterns
        traces = fetch_traces_from_langsmith(
            client_id_pattern=["pattern1", "pattern2"],
            start_time="2024-01-01T00:00:00",
            end_time="2024-01-01T12:00:00"
        )
    """
    # Parse time window
    start_dt, end_dt = _parse_time_window(start_time, end_time, hours_window)

    # Build metadata filter
    metadata_filter = _build_metadata_filter(client_id_pattern)

    # Display configuration
    _print_fetch_config(client_id_pattern, start_dt, end_dt, metadata_filter)

    try:
        if project == "longcut-staging":
            workspace_id = os.getenv("STAGING_WORKSPACE_ID")
        else:
            workspace_id = os.getenv("PROD_WORKSPACE_ID")

        client = Client(workspace_id=workspace_id)

        # Fetch runs in batches and build threads
        print("\n📥 Fetching and processing traces...")
        threads = build_threads_from_runs(
            fetch_runs_in_batches(
                client=client,
                project=project,
                start_time=start_dt,
                end_time=end_dt,
                metadata_filter=metadata_filter,
            ),
            error_threshold=80.0,
        )

        # Save to database if requested
        if save_to_db and threads:
            save_threads_to_database(threads)

        # Save to local files if requested
        if local_save and threads:
            save_threads_to_files(threads, project)

        print(f"\n✅ Complete: Retrieved {len(threads)} conversation threads")
        return threads

    except Exception as e:
        print(f"❌ Error fetching traces from LangSmith: {e}")
        import traceback

        traceback.print_exc()
        raise


def _parse_time_window(
    start_time: Optional[datetime | str],
    end_time: Optional[datetime | str],
    hours_window: int,
) -> tuple[Optional[datetime], Optional[datetime]]:
    """Parse and validate time window parameters."""
    start_dt: Optional[datetime] = None
    end_dt: Optional[datetime] = None

    if start_time:
        # Parse start_time
        if isinstance(start_time, str):
            start_dt = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
        else:
            start_dt = start_time

        # Parse or calculate end_time
        if end_time:
            if isinstance(end_time, str):
                end_dt = datetime.fromisoformat(end_time.replace("Z", "+00:00"))
            else:
                end_dt = end_time
        else:
            # Auto-calculate end time
            end_dt = start_dt + timedelta(hours=hours_window)
            print(
                f"📅 Auto-calculated end time: {end_dt.isoformat()} "
                f"(start + {hours_window} hours)"
            )

    return start_dt, end_dt


def _build_metadata_filter(
    client_id_pattern: str | List[str],
) -> Dict[str, str | List[str]]:
    """Build metadata filter from client_id pattern(s)."""
    if isinstance(client_id_pattern, list):
        # Multiple patterns - OR logic
        return {"client_id": [f"contains:{p}" for p in client_id_pattern]}
    else:
        # Single pattern
        return {"client_id": f"contains:{client_id_pattern}"}


def _print_fetch_config(
    client_id_pattern: str | List[str],
    start_dt: Optional[datetime],
    end_dt: Optional[datetime],
    metadata_filter: Dict,
) -> None:
    """Print configuration summary for the fetch operation."""
    # Metadata filter
    if isinstance(client_id_pattern, list):
        print(f"\n📊 Client ID patterns (OR): {len(client_id_pattern)}")
        for p in client_id_pattern:
            print(f"   - contains:{p}")
    else:
        print(f"\n📊 Metadata filter: {json.dumps(metadata_filter)}")

    # Time window
    if start_dt and end_dt:
        duration_hours = (
            end_dt.replace(tzinfo=None) - start_dt.replace(tzinfo=None)
        ).total_seconds() / 3600
        print(f"🕒 Time window: {start_dt.isoformat()} to {end_dt.isoformat()}")
        print(f"   Duration: {duration_hours:.1f} hours")
    elif start_dt:
        print(f"🕒 Time window: {start_dt.isoformat()} to now")
    else:
        print("⚠️  No time window specified, searching all traces")
