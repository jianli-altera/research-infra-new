#!/usr/bin/env python3
"""
LangSmith-related utility functions for fetching and processing traces.
"""

import json
from typing import Optional, Dict, List
from datetime import datetime
from langsmith import Client
from fundamental_ocean.migration.langsmith_export.langsmith_utils.batch_processor import (
    fetch_and_process_with_limit,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.file_saver import (
    save_threads_to_files,
)


def calculate_time_window(timestamp_str: Optional[str]) -> Optional[float]:
    """
    Calculate time window in days from a timestamp string.

    Args:
        timestamp_str: Timestamp string in various formats

    Returns:
        Days parameter for LangSmith API (includes 2-hour buffer) or None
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
            # Try common formats
            for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"]:
                try:
                    timestamp = datetime.strptime(timestamp_str, fmt)
                    break
                except ValueError:
                    continue
            else:
                raise ValueError(f"Could not parse timestamp: {timestamp_str}")

        # Calculate hours from timestamp to now
        time_diff = datetime.now() - timestamp.replace(tzinfo=None)
        hours_diff = time_diff.total_seconds() / 3600

        # Add 2-hour buffer (1 hour before, 1 hour after the timestamp)
        days_param = (hours_diff + 2) / 24  # Convert to days for the API

        print(
            f"🕒 Using time window: {days_param:.2f} days from now (includes 2-hour buffer)"
        )
        print(f"   Benchmark timestamp: {timestamp_str}")
        print(
            f"   Search window: ~{hours_diff - 1:.1f} to ~{hours_diff + 1:.1f} hours ago"
        )

        return days_param

    except Exception as e:
        print(f"⚠️  Could not parse timestamp '{timestamp_str}': {e}")
        print("   Falling back to searching all traces (no time filter)")
        return None


def fetch_traces_from_langsmith(
    run_pattern: str,
    timestamp_str: Optional[str],
    project: str,
    save_to_db: bool = True,
    local_save: bool = False,
) -> List[Dict]:
    """
    Fetch traces from LangSmith using run pattern and optional timestamp.

    Args:
        run_pattern: Run pattern to search for in client_id
        timestamp_str: Optional timestamp string to narrow search window
        project: LangSmith project name
        save_to_db: Whether to save to database (False for local download)
        dry_run: If True, only show what would be done

    Returns:
        List of conversation threads
    """
    # Build metadata filter
    metadata_filter = {"client_id": f"contains:{run_pattern}"}
    print(f"\n📊 Metadata filter: {json.dumps(metadata_filter)}")

    # Calculate time window from timestamp
    days_param = calculate_time_window(timestamp_str)

    if dry_run:
        print("\n🔍 DRY RUN - Would execute:")
        print(f"   1. Fetch traces from LangSmith with filter: {metadata_filter}")
        if days_param:
            print(f"      Time window: {days_param:.2f} days")
        return []

    print("\n📥 Fetching traces from LangSmith...")

    try:
        client = Client()
        threads = fetch_and_process_with_limit(
            client=client,
            project=project,
            days=days_param,  # Use calculated time window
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
