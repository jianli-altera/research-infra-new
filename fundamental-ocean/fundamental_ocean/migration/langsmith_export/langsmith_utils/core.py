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
    save_agent_traces_only,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.file_saver import (
    save_threads_to_files,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.thread_builder import (
    build_threads_from_runs,
)
from fundamental_ocean.utils.distributed_rate_limiter import (
    create_langsmith_rate_limiter,
)
from langsmith import Client

# Global rate limiter dict reference - will be initialized on first use
_rate_limiter_dict = None


def _get_rate_limiter_dict():
    """Get or create the global rate limiter dict."""
    global _rate_limiter_dict
    if _rate_limiter_dict is None:
        import modal
        _rate_limiter_dict = modal.Dict.from_name(
            "langsmith-rate-limits",
            create_if_missing=True
        )
    return _rate_limiter_dict


def fetch_traces_from_langsmith(
    client_id_pattern: str | List[str],
    start_time: Optional[datetime | str] = None,
    end_time: Optional[datetime | str] = None,
    project: str = "longcut-benchmark",
    save_to_db: bool = True,
    local_save: bool = False,
    hours_window: int = 2,
    exact_match: bool = False,
    rate_limiter_dict: Optional[Dict] = None,
) -> tuple[Dict[str, List[Dict]], Dict[str, List[str]]]:
    """
    Fetch conversation traces from LangSmith and optionally save them.

    This is the main entry point for fetching LangSmith data. It handles:
    - Time window parsing and validation
    - Filtering by client_id pattern(s)
    - Batched fetching with error filtering
    - Optional database and local file saving
    - Distributed rate limiting across Modal containers

    Args:
        client_id_pattern: String or list of strings to match in client_id metadata.
                          If exact_match=False, supports substring matching (e.g., "benchmark-123"
                          will match "test-benchmark-123-v2").
                          If exact_match=True, only exact matches are returned.
        start_time: Start of time window (datetime or ISO string). If None, fetches all.
        end_time: End of time window (datetime or ISO string). If None but start_time
                 is provided, defaults to start_time + hours_window.
        project: LangSmith project name (default: "longcut-benchmark").
        save_to_db: If True, saves traces to database (default: True).
        local_save: If True, saves traces to local JSON files (default: False).
        hours_window: Hours to add to start_time if end_time not provided (default: 2).
        exact_match: If True, uses exact matching for client_id. If False, uses substring
                    matching (default: False).
        rate_limiter_dict: Optional Modal Dict for rate limiting. If None, will attempt to create one.
                          Should be passed from Modal function context for proper distributed coordination.

    Returns:
        Tuple of:
        - Dictionary mapping trace_id to list of run dictionaries representing the
          conversation thread
        - Dictionary mapping client_id to list of agent_trace_ids (supports multiple traces per client_id)
          (only populated if save_to_db=True)

    Example:
        # Fetch last 2 hours of traces for a specific benchmark
        traces, client_mapping = fetch_traces_from_langsmith(
            client_id_pattern="benchmark-run-123",
            start_time=datetime.now() - timedelta(hours=2),
            save_to_db=True
        )

        # Fetch multiple patterns
        traces, client_mapping = fetch_traces_from_langsmith(
            client_id_pattern=["pattern1", "pattern2"],
            start_time="2024-01-01T00:00:00",
            end_time="2024-01-01T12:00:00"
        )
    """
    # Parse time window
    start_dt, end_dt = _parse_time_window(start_time, end_time, hours_window)

    # Build metadata filter
    metadata_filter = _build_metadata_filter(client_id_pattern, exact_match)

    # Display configuration
    _print_fetch_config(
        client_id_pattern, start_dt, end_dt, metadata_filter, exact_match
    )

    try:
        if project == "longcut-staging":
            workspace_id = os.getenv("STAGING_WORKSPACE_ID")
        else:
            workspace_id = os.getenv("PROD_WORKSPACE_ID")

        client = Client(workspace_id=workspace_id)

        # Create rate limiter internally
        # Use provided dict or create one (provided dict ensures proper Modal context)
        if rate_limiter_dict is None:
            rate_limiter_dict = _get_rate_limiter_dict()

        rate_limiter = create_langsmith_rate_limiter(
            dict_ref=rate_limiter_dict,
            start_time=start_dt,
            end_time=end_dt
        )

        # Clear any expired backoff state from previous runs
        rate_limiter.clear_expired_backoff()

        # Fetch runs in batches and build threads
        print("\n📥 Fetching and processing traces...")
        threads = build_threads_from_runs(
            fetch_runs_in_batches(
                client=client,
                project=project,
                start_time=start_dt,
                end_time=end_dt,
                metadata_filter=metadata_filter,
                rate_limiter=rate_limiter,
            ),
            error_threshold=80.0,
        )

        # Save to database if requested and get client_id mapping
        client_id_to_agent_trace_id = {}
        if save_to_db and threads:
            # Save ONLY agent traces without creating dummy executions
            _, client_id_to_agent_trace_id = save_agent_traces_only(threads)
        # Save to local files if requested
        if local_save and threads:
            save_threads_to_files(threads, project)

        print(f"\n✅ Complete: Retrieved {len(threads)} conversation threads")
        return threads, client_id_to_agent_trace_id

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
    exact_match: bool = False,
) -> Dict[str, str | List[str]]:
    """Build metadata filter from client_id pattern(s).

    Args:
        client_id_pattern: Single pattern or list of patterns
        exact_match: If True, use exact matching. If False, use contains matching
    """
    if isinstance(client_id_pattern, list):
        # Multiple patterns - OR logic
        if exact_match:
            # For exact match with multiple values, just pass the list
            return {"client_id": client_id_pattern}
        else:
            return {"client_id": [f"contains:{p}" for p in client_id_pattern]}
    else:
        # Single pattern
        if exact_match:
            return {"client_id": client_id_pattern}
        else:
            return {"client_id": f"contains:{client_id_pattern}"}


def _print_fetch_config(
    client_id_pattern: str | List[str],
    start_dt: Optional[datetime],
    end_dt: Optional[datetime],
    metadata_filter: Dict,
    exact_match: bool = False,
) -> None:
    """Print configuration summary for the fetch operation."""
    # Metadata filter
    match_type = "exact" if exact_match else "contains"
    if isinstance(client_id_pattern, list):
        print(
            f"\n📊 Client ID patterns ({match_type} match, OR): {len(client_id_pattern)}"
        )
        for p in client_id_pattern:
            print(f"   - {p}")
    else:
        print(f"\n📊 Client ID ({match_type} match): {client_id_pattern}")
        print(f"   Metadata filter: {json.dumps(metadata_filter)}")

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
