#!/usr/bin/env python3
"""
LangSmith data fetching with time-based pagination and duplicate tracking.
"""

import time
from datetime import datetime, timezone, timedelta
from typing import Dict, Any
from uuid import UUID
from langsmith import Client  # type: ignore


def _sanitize_for_json(obj: Any) -> Any:
    """Recursively convert UUIDs and other non-serializable objects to strings."""
    if isinstance(obj, UUID):
        return str(obj)
    elif isinstance(obj, dict):
        return {key: _sanitize_for_json(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [_sanitize_for_json(item) for item in obj]
    elif isinstance(obj, datetime):
        return obj.isoformat()
    else:
        return obj


def fetch_runs_generator(
    client: Client,
    project: str,
    days: float = 1,
    metadata_filter: Dict | None = None,
):
    """Generator that yields batches of runs from LangSmith with time-based pagination.

    Args:
        client: LangSmith client
        project: Project name
        days: Number of days to look back (supports fractional days, e.g., 0.125 for 3 hours)
        metadata_filter: Optional metadata filter dictionary
    """
    original_end_time = datetime.now(timezone.utc)
    original_start_time = original_end_time - timedelta(days=days)

    seen_run_ids = set()  # Track run IDs to prevent duplicates
    total_duplicates_skipped = 0  # Track total duplicates across all batches
    current_start_time = original_start_time
    batch_duration = timedelta(hours=1)  # Process 1 hour chunks at a time
    total_runs_yielded = 0

    print(f"📦 Fetching runs from {project} (last {days} days)")
    print(
        f"🕐 Time range: {original_start_time.isoformat()} to {original_end_time.isoformat()}"
    )

    while current_start_time < original_end_time:
        # Set the end time for this batch (either 1 hour later or the original end time)
        batch_end_time = min(current_start_time + batch_duration, original_end_time)

        print(
            f"Fetching runs from {current_start_time.isoformat()} to {batch_end_time.isoformat()}"
        )

        try:
            runs = list(
                client.list_runs(
                    project_name=project,
                    start_time=current_start_time,
                    end_time=batch_end_time,
                )
            )

            if not runs:
                print("  📊 No runs found in this time window")
                # Move to next time window
                current_start_time = batch_end_time
                continue

            # Convert to dict format - let's see ALL available fields
            if total_runs_yielded == 0:  # First batch - debug what fields are available
                sample_run = runs[0]
                print(f"🔍 All run attributes: {dir(sample_run)}")
                print(f"🔍 Run object type: {type(sample_run)}")

            batch = []
            duplicates_in_batch = 0
            for r in runs:
                run_id = str(r.id)

                # Skip if we've already seen this run ID
                if run_id in seen_run_ids:
                    duplicates_in_batch += 1
                    continue

                run_dict = _convert_run_to_dict(r, run_id)

                # Apply metadata filtering if specified
                if metadata_filter and not _passes_metadata_filter(
                    run_dict, metadata_filter
                ):
                    continue

                # Add to seen set and batch
                seen_run_ids.add(run_id)
                batch.append(run_dict)

            total_duplicates_skipped += duplicates_in_batch
            total_runs_yielded += len(batch)

            print(f"  📊 Fetched {len(batch)} runs (total: {total_runs_yielded})")

            # Log duplicate and metadata filtering results
            if duplicates_in_batch > 0:
                print(
                    f"  🔄 Skipped {duplicates_in_batch} duplicate runs in this batch"
                )

            if metadata_filter and len(batch) + duplicates_in_batch < len(runs):
                filtered_out = len(runs) - len(batch) - duplicates_in_batch
                print(
                    f"  📋 Metadata filter excluded {filtered_out}/{len(runs)} runs in this batch"
                )

            # Yield the batch for processing
            if batch:  # Only yield if we have runs
                yield batch

            # Move to next time window
            current_start_time = batch_end_time

            time.sleep(0.1)  # Rate limiting

        except Exception as e:
            print(
                f"Error fetching time window {current_start_time} to {batch_end_time}: {e}"
            )
            # Move to next time window even on error
            current_start_time = batch_end_time

    print(f"✅ Completed fetching. Total unique runs: {total_runs_yielded}")
    print(f"🔄 Total duplicates skipped: {total_duplicates_skipped}")


def _convert_run_to_dict(r, run_id: str) -> Dict:
    """Convert a LangSmith run object to dictionary format."""

    # Helper to safely convert to string
    def safe_str(val):
        return str(val) if val is not None else None

    return {
        "run_id": run_id,
        "trace_id": safe_str(r.trace_id),
        "name": r.name,
        "start_time": r.start_time.isoformat() if r.start_time else None,
        "end_time": r.end_time.isoformat() if r.end_time else None,
        "inputs": _sanitize_for_json(r.inputs or {}),
        "outputs": _sanitize_for_json(r.outputs or {}),
        "error": r.error,
        "session_id": getattr(r, "session_id", None),
        "parent_run_id": safe_str(getattr(r, "parent_run_id", None)),
        "root_run_id": safe_str(getattr(r, "root_run_id", None)),
        "metadata": _sanitize_for_json(getattr(r, "metadata", {})),
    }


def _passes_metadata_filter(run_dict: Dict, metadata_filter: Dict) -> bool:
    """Check if a run passes the metadata filter.

    Supports both exact matching and substring matching:
    - For regular values: performs exact match
    - For values starting with 'contains:': performs substring match
    """
    metadata = run_dict["metadata"] or {}
    for key, expected_value in metadata_filter.items():
        if key not in metadata:
            return False

        metadata_value = str(metadata[key])
        expected_value_str = str(expected_value)

        # Check if this is a substring match request
        if expected_value_str.startswith("contains:"):
            substring = expected_value_str[9:]  # Remove 'contains:' prefix
            if substring not in metadata_value:
                return False
        else:
            # Regular exact match
            if metadata_value != expected_value_str:
                return False
    return True
