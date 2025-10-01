#!/usr/bin/env python3
"""
LangSmith-related utility functions for fetching and processing traces.
"""

import json
from typing import Optional, Dict, List
from datetime import datetime
from langsmith import Client  # type: ignore
from fundamental_ocean.migration.langsmith_export.langsmith_utils.batch_processor import (
    fetch_and_process_with_limit,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.file_saver import (
    save_threads_to_files,
)


def parse_time_window(
    timestamp_str: Optional[str], end_time_str: Optional[str] = None
) -> Optional[Dict[str, datetime]]:
    """
    Parse start and end timestamps into datetime objects.

    Args:
        timestamp_str: Start timestamp string in various formats
        end_time_str: Optional end timestamp string (defaults to now)

    Returns:
        Dict with 'start_time' and 'end_time' datetime objects or None
    """
    if not timestamp_str:
        print("⚠️  No timestamp found in metadata, searching all traces")
        return None

    try:
        # Parse timestamp - handle different formats
        if "T" in timestamp_str:
            # ISO format
            timestamp = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
        else:
            # This handles formats like "2025-10-01 18:16:20+00:00"
            timestamp = datetime.fromisoformat(timestamp_str)

        # Parse end time if provided
        if end_time_str:
            if "T" in end_time_str:
                end_time = datetime.fromisoformat(end_time_str.replace("Z", "+00:00"))
            else:
                end_time = datetime.fromisoformat(end_time_str)
        else:
            end_time = datetime.now()

        # Calculate the actual search window for display
        window_duration = (
            end_time.replace(tzinfo=None) - timestamp.replace(tzinfo=None)
        ).total_seconds() / 3600

        print("🕒 Parsed time window:")
        print(f"   Start: {timestamp_str} -> {timestamp.isoformat()}")
        if end_time_str:
            print(f"   End: {end_time_str} -> {end_time.isoformat()}")
        else:
            print(f"   End: now -> {end_time.isoformat()}")
        print(f"   Window duration: {window_duration:.1f} hours")

        return {
            "start_time": timestamp,
            "end_time": end_time,
        }

    except Exception as e:
        print(f"⚠️  Could not parse timestamp '{timestamp_str}': {e}")
        print("   Falling back to searching all traces (no time filter)")
        return None


def fetch_traces_from_langsmith(
    run_pattern: str,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    project: str = "longcut-benchmark",
    save_to_db: bool = True,
    local_save: bool = False,
) -> List[Dict]:
    """
    Fetch traces from LangSmith using run pattern and time window.

    Args:
        run_pattern: Run pattern to search for in client_id
        start_time: Optional start time for search window
        end_time: Optional end time for search window (defaults to now)
        project: LangSmith project name
        save_to_db: Whether to save to database (False for local download)
        local_save: Whether to save locally

    Returns:
        List of conversation threads
    """
    # Build metadata filter
    metadata_filter = {"client_id": f"contains:{run_pattern}"}
    print(f"\n📊 Metadata filter: {json.dumps(metadata_filter)}")

    # Display time window if provided
    if start_time:
        print(
            f"🕒 Time window: {start_time.isoformat()} to {(end_time or datetime.now()).isoformat()}"
        )

    print("\n📥 Fetching traces from LangSmith...")

    try:
        client = Client()

        threads = fetch_and_process_with_limit(
            client=client,
            project=project,
            start_time=start_time,
            end_time=end_time,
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
