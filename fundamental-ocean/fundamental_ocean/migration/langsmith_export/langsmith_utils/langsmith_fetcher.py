#!/usr/bin/env python3
"""
LangSmith data fetching with time-based pagination and duplicate tracking.
"""

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict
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
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    metadata_filter: Dict | None = None,
):
    """Generator that yields batches of runs from LangSmith with time-based pagination.

    Args:
        client: LangSmith client
        project: Project name
        start_time: Start time for the search (optional, if None fetches all runs)
        end_time: End time for the search (optional, defaults to now)
        metadata_filter: Optional metadata filter dictionary (will be converted to query syntax)
    """
    # Determine time range
    original_end_time = end_time or datetime.now(timezone.utc)
    original_start_time = start_time

    # Ensure timezone awareness
    if original_end_time.tzinfo is None:
        original_end_time = original_end_time.replace(tzinfo=timezone.utc)
    if original_start_time and original_start_time.tzinfo is None:
        original_start_time = original_start_time.replace(tzinfo=timezone.utc)

    seen_run_ids = set()  # Track run IDs to prevent duplicates
    total_duplicates_skipped = 0  # Track total duplicates across all batches
    total_runs_yielded = 0

    print(f"📦 Fetching runs from {project}")
    if original_start_time and original_end_time:
        print(
            f"🕐 Time range: {original_start_time.isoformat()} to {original_end_time.isoformat()}"
        )
    else:
        print("🕐 No time constraints specified")

    # Convert metadata filter to LangSmith query syntax
    filter_query = None
    if metadata_filter:
        filter_parts = []
        for key, value in metadata_filter.items():
            # Handle list of patterns (OR logic) - must be done client-side
            if isinstance(value, list):
                print(f"⚠️  Note: OR filtering for {key} will be done client-side")
                # Don't add to filter_query - LangSmith doesn't support OR
                continue
            elif isinstance(value, str) and value.startswith("contains:"):
                # For substring matching, we need to fetch all and filter client-side
                # LangSmith doesn't support substring matching in metadata filters
                # So we'll fetch with a broader time window and filter in Python
                print(f"⚠️  Note: Substring matching for {key} will be done client-side")
                # Don't add to filter_query
                continue
            else:
                # Exact match - this is supported
                filter_parts.append(
                    f'and(eq(metadata_key, "{key}"), eq(metadata_value, "{value}"))'
                )

        if filter_parts:
            filter_query = (
                "and(" + ", ".join(filter_parts) + ")"
                if len(filter_parts) > 1
                else filter_parts[0]
            )
            print(f"📋 Using filter: {filter_query}")

    # If no time constraints, fetch all at once
    if original_start_time is None:
        try:
            print("Fetching all runs (no time constraints)")
            kwargs = {"project_name": project}
            if filter_query:
                kwargs["filter"] = filter_query

            runs = list(client.list_runs(**kwargs))

            if not runs:
                print("  📊 No runs found")
                return

            # Process all runs in one batch
            batch = []
            for r in runs:
                run_id = str(r.id)

                if run_id in seen_run_ids:
                    total_duplicates_skipped += 1
                    continue

                run_dict = _convert_run_to_dict(r, run_id)

                # Apply client-side filtering for substring matches
                if metadata_filter and not _passes_metadata_filter(
                    run_dict, metadata_filter
                ):
                    continue

                seen_run_ids.add(run_id)
                batch.append(run_dict)

            total_runs_yielded += len(batch)
            print(f"  📊 Fetched {len(batch)} runs")

            if batch:
                yield batch

            return
        except Exception as e:
            print(f"Error fetching runs: {e}")
            return

    # Time-based pagination
    current_start_time = original_start_time
    batch_duration = timedelta(hours=1)  # Process 1 hour chunks at a time

    while current_start_time < original_end_time:
        # Set the end time for this batch (either 1 hour later or the original end time)
        batch_end_time = min(current_start_time + batch_duration, original_end_time)

        print(
            f"Fetching runs from {current_start_time.isoformat()} to {batch_end_time.isoformat()}"
        )

        try:
            kwargs = {
                "project_name": project,
                "start_time": current_start_time,
                "end_time": batch_end_time,
            }
            if filter_query:
                kwargs["filter"] = filter_query

            runs = list(client.list_runs(**kwargs))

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

                # Apply client-side filtering for substring matches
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

            # Log duplicate results
            if duplicates_in_batch > 0:
                print(
                    f"  🔄 Skipped {duplicates_in_batch} duplicate runs in this batch"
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

    Only used for substring matching since LangSmith API handles exact matches.
    Supports both single patterns and lists of patterns (OR logic).
    """
    metadata = run_dict.get("metadata") or {}

    for key, value in metadata_filter.items():
        # Handle list of patterns (OR logic)
        if isinstance(value, list):
            # Check if ANY of the patterns match
            matched = False
            for pattern in value:
                if isinstance(pattern, str) and pattern.startswith("contains:"):
                    substring = pattern[9:]  # Remove 'contains:' prefix

                    if key in metadata:
                        metadata_value = str(metadata[key])
                        if substring in metadata_value:
                            matched = True
                            break

            if not matched:
                return False

        # Handle single pattern
        elif isinstance(value, str) and value.startswith("contains:"):
            # Substring match
            substring = value[9:]  # Remove 'contains:' prefix

            if key not in metadata:
                return False

            metadata_value = str(metadata[key])
            if substring not in metadata_value:
                return False
        # Exact matches are handled by the API filter, so we don't check them here

    return True
