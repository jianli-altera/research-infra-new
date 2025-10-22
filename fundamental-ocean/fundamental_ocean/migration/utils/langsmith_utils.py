#!/usr/bin/env python3
"""
LangSmith-related utility functions for fetching and processing traces.
"""

import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from fundamental_ocean.migration.langsmith_export.langsmith_utils.batch_processor import (
    fetch_and_process_with_limit,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.file_saver import (
    save_threads_to_files,
)
from langsmith import Client  # type: ignore


def fetch_traces_from_langsmith(
    client_id_pattern: str | List[str],
    start_time: Optional[datetime | str] = None,
    end_time: Optional[datetime | str] = None,
    project: str = "longcut-benchmark",
    save_to_db: bool = True,
    local_save: bool = False,
    hours_window: int = 2,
) -> List[Dict]:
    """
    Fetch traces from LangSmith using client_id pattern(s) and time window.

    Args:
        client_id_pattern: Pattern(s) to search for in client_id (string or list of strings)
        start_time: Optional start time as datetime or ISO format string
        end_time: Optional end time as datetime or ISO format string.
                 If not provided and start_time is given, defaults to start_time + hours_window
        project: LangSmith project name
        save_to_db: Whether to save to database (False for local download)
        local_save: Whether to save locally
        hours_window: Number of hours to add to start_time if end_time is not provided (default: 2)

    Returns:
        List of conversation threads
    """
    # Parse and calculate time window
    start_dt: Optional[datetime] = None
    end_dt: Optional[datetime] = None

    if start_time:
        # Parse start_time if it's a string
        if isinstance(start_time, str):
            if "T" in start_time:
                start_dt = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
            else:
                start_dt = datetime.fromisoformat(start_time)
        else:
            start_dt = start_time

        # Parse or calculate end_time
        if end_time:
            if isinstance(end_time, str):
                if "T" in end_time:
                    end_dt = datetime.fromisoformat(end_time.replace("Z", "+00:00"))
                else:
                    end_dt = datetime.fromisoformat(end_time)
            else:
                end_dt = end_time
        else:
            # Auto-calculate end time as start + hours_window
            end_dt = start_dt + timedelta(hours=hours_window)
            print(
                f"📅 Auto-calculated end time: {end_dt.isoformat()} (start + {hours_window} hours)"
            )

    # Build metadata filter (support both single pattern and list of patterns)
    if isinstance(client_id_pattern, list):
        # Multiple patterns - will match any of them (OR logic)
        metadata_filter = {"client_id": [f"contains:{p}" for p in client_id_pattern]}
        print(f"\n📊 Metadata filter (OR): {len(client_id_pattern)} patterns")
        for p in client_id_pattern:
            print(f"   - contains:{p}")
    else:
        # Single pattern
        metadata_filter = {"client_id": f"contains:{client_id_pattern}"}
        print(f"\n📊 Metadata filter: {json.dumps(metadata_filter)}")

    # Display time window if provided
    if start_dt:
        window_duration = (
            (
                end_dt.replace(tzinfo=None) - start_dt.replace(tzinfo=None)
            ).total_seconds()
            / 3600
            if end_dt
            else 0
        )
        print(
            f"🕒 Time window: {start_dt.isoformat()} to {end_dt.isoformat() if end_dt else 'now'}"
        )
        print(f"   Window duration: {window_duration:.1f} hours")
    else:
        print("⚠️  No time window specified, searching all traces")

    print("\n📥 Fetching traces from LangSmith...")

    try:
        client = Client()

        threads = fetch_and_process_with_limit(
            client=client,
            project=project,
            start_time=start_dt,
            end_time=end_dt,
            limit=None,  # No limit, get all matching traces
            metadata_filter=metadata_filter,
            error_threshold=80.0,  # Default error threshold
            save_to_db=save_to_db,  # Save to DB only if requested
        )
        if local_save:
            save_threads_to_files(threads, project)
        return threads

    except Exception as e:
        print(f"❌ Error fetching traces from LangSmith: {e}")
        import traceback

        traceback.print_exc()
        raise
