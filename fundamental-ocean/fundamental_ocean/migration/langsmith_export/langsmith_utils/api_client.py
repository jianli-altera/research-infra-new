#!/usr/bin/env python3
"""
LangSmith API client for fetching runs with time-based pagination.

This module handles the low-level communication with the LangSmith API,
including batching, pagination, and deduplication.
"""

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Generator, Optional
from uuid import UUID

from langsmith import Client  # type: ignore

from fundamental_ocean.utils.distributed_rate_limiter import (
    DistributedRateLimiter,
    create_langsmith_rate_limiter,
)


def _parse_retry_after(error: Exception) -> Optional[float]:
    """
    Try to parse Retry-After header from a rate limit error.

    Args:
        error: Exception that may contain rate limit info

    Returns:
        Retry-After value in seconds, or None if not found
    """
    # Try to extract from error message
    error_str = str(error)

    # Look for patterns like "Retry-After: 10" or "retry after 10 seconds"
    import re

    patterns = [
        r"retry[- ]after[:\s]+(\d+)",
        r"retry in (\d+) second",
    ]

    for pattern in patterns:
        match = re.search(pattern, error_str, re.IGNORECASE)
        if match:
            try:
                return float(match.group(1))
            except (ValueError, IndexError):
                pass

    return None


def fetch_runs_in_batches(
    client: Client,
    project: str,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    metadata_filter: Optional[Dict] = None,
    rate_limiter: Optional[DistributedRateLimiter] = None,
) -> Generator[list[Dict], None, None]:
    """
    Fetch runs from LangSmith in time-based batches.

    Yields batches of runs, handling pagination and deduplication automatically.
    Processes data in 1-hour chunks to avoid timeouts and memory issues.

    Args:
        client: LangSmith client instance
        project: LangSmith project name
        start_time: Start of time window (None = fetch all)
        end_time: End of time window (None = now)
        metadata_filter: Filter dict (e.g., {"client_id": "contains:pattern"})
        rate_limiter: DistributedRateLimiter instance (required for Modal deployments)

    Yields:
        Lists of run dictionaries
    """
    # Build API filter from metadata_filter
    api_filter = _build_api_filter(metadata_filter)

    # Rate limiter is required
    if rate_limiter is None:
        raise ValueError(
            "rate_limiter is required. Pass a DistributedRateLimiter instance "
            "or use create_langsmith_rate_limiter() helper."
        )

    # Track seen runs to prevent duplicates across batches
    seen_run_ids = set()
    total_runs = 0
    total_duplicates = 0

    print(f"📦 Fetching runs from project: {project}")
    _print_time_range(start_time, end_time)
    if api_filter:
        print(f"📋 API filter: {api_filter}")

    # If no time constraints, fetch everything at once
    if start_time is None:
        for batch in _fetch_all_runs(
            client, project, api_filter, metadata_filter, seen_run_ids, rate_limiter
        ):
            batch_size = len(batch)
            total_runs += batch_size
            print(f"  📊 Batch: {batch_size} runs (total: {total_runs})")
            if batch:
                yield batch
        return

    # Time-based pagination for bounded queries
    current_start = start_time
    end_dt = end_time or datetime.now(timezone.utc)

    # Ensure timezone awareness
    if current_start.tzinfo is None:
        current_start = current_start.replace(tzinfo=timezone.utc)
    if end_dt.tzinfo is None:
        end_dt = end_dt.replace(tzinfo=timezone.utc)

    batch_duration = timedelta(hours=1)  # 1-hour chunks

    while current_start < end_dt:
        batch_end = min(current_start + batch_duration, end_dt)

        print(
            f"Fetching {current_start.isoformat()} to {batch_end.isoformat()}",
            end="",
        )

        try:
            # Acquire rate limit permission before making API call
            rate_limiter.acquire()

            # Retry loop for handling 429 errors
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    runs = list(
                        client.list_runs(
                            project_name=project,
                            start_time=current_start,
                            end_time=batch_end,
                            filter=api_filter,
                        )
                    )
                    break  # Success, exit retry loop
                except Exception as e:
                    # Check if this is a rate limit error
                    error_str = str(e).lower()
                    is_rate_limit = (
                        "429" in error_str
                        or "rate limit" in error_str
                        or "too many requests" in error_str
                    )

                    if is_rate_limit and attempt < max_retries - 1:
                        # Parse Retry-After header if available
                        retry_after = _parse_retry_after(e)
                        rate_limiter.report_rate_limit_error(retry_after)

                        # Wait for backoff period then retry this batch
                        print(
                            f" ⚠️  Rate limited (attempt {attempt + 1}/{max_retries}), waiting for backoff..."
                        )

                        # Acquire rate limiter slot for retry
                        # This blocks until both:
                        # 1. Backoff period expires (from 429)
                        # 2. A rate limit slot is available (proactive limiting)
                        # This prevents thundering herd when multiple containers retry simultaneously
                        rate_limiter.acquire()

                        print(f" ✅ Backoff expired, retrying...")
                        # Continue to next retry attempt
                    else:
                        # Either not a rate limit error, or we've exhausted retries
                        if is_rate_limit:
                            print(
                                f" → Rate limit retry exhausted after {max_retries} attempts"
                            )
                        raise  # Re-raise to be caught by outer handler

            if not runs:
                print(" → No runs")
                current_start = batch_end
                continue

            # Convert to dict and deduplicate
            batch = []
            batch_duplicates = 0

            for run in runs:
                run_id = str(run.id)

                if run_id in seen_run_ids:
                    batch_duplicates += 1
                    continue

                run_dict = _convert_run_to_dict(run)

                # Apply client-side metadata filtering (for substring/OR logic)
                if metadata_filter and not _passes_metadata_filter(
                    run_dict, metadata_filter
                ):
                    continue

                seen_run_ids.add(run_id)
                batch.append(run_dict)

            total_runs += len(batch)
            total_duplicates += batch_duplicates

            print(f" → {len(batch)} runs (total: {total_runs})")
            if batch_duplicates:
                print(f"  🔄 Skipped {batch_duplicates} duplicates")

            if batch:
                yield batch

            current_start = batch_end

        except Exception as e:
            print(f" → Error: {e}")
            current_start = batch_end

    print(f"✅ Fetch complete: {total_runs} unique runs")
    if total_duplicates:
        print(f"🔄 Skipped {total_duplicates} duplicates")


def _fetch_all_runs(
    client: Client,
    project: str,
    api_filter: Optional[str],
    metadata_filter: Optional[Dict],
    seen_run_ids: set,
    rate_limiter: DistributedRateLimiter,
) -> Generator[list[Dict], None, None]:
    """Fetch all runs without time constraints."""
    print("Fetching all runs (no time constraints)")

    kwargs = {"project_name": project}
    if api_filter:
        kwargs["filter"] = api_filter

    # Acquire rate limit permission before making API call
    rate_limiter.acquire()

    # Retry loop for handling 429 errors
    max_retries = 3
    for attempt in range(max_retries):
        try:
            runs = list(client.list_runs(**kwargs))
            break  # Success, exit retry loop
        except Exception as e:
            # Check if this is a rate limit error
            error_str = str(e).lower()
            is_rate_limit = (
                "429" in error_str
                or "rate limit" in error_str
                or "too many requests" in error_str
            )

            if is_rate_limit and attempt < max_retries - 1:
                # Parse Retry-After header if available
                retry_after = _parse_retry_after(e)
                rate_limiter.report_rate_limit_error(retry_after)

                # Wait for backoff period then retry
                print(
                    f"  ⚠️  Rate limited (attempt {attempt + 1}/{max_retries}), waiting for backoff..."
                )

                # Acquire rate limiter slot for retry
                # This blocks until both:
                # 1. Backoff period expires (from 429)
                # 2. A rate limit slot is available (proactive limiting)
                # This prevents thundering herd when multiple containers retry simultaneously
                rate_limiter.acquire()

                print(f"  ✅ Backoff expired, retrying...")
                # Continue to next retry attempt
            else:
                # Either not a rate limit error, or we've exhausted retries
                if is_rate_limit:
                    print(
                        f"  → Rate limit retry exhausted after {max_retries} attempts"
                    )
                raise  # Re-raise to allow caller to handle

    if not runs:
        print("  📊 No runs found")
        return

    batch = []
    for run in runs:
        run_id = str(run.id)

        if run_id in seen_run_ids:
            continue

        run_dict = _convert_run_to_dict(run)

        # Apply client-side metadata filtering
        if metadata_filter and not _passes_metadata_filter(run_dict, metadata_filter):
            continue

        seen_run_ids.add(run_id)
        batch.append(run_dict)

    if batch:
        yield batch


def _build_api_filter(metadata_filter: Optional[Dict]) -> Optional[str]:
    """
    Build LangSmith API filter query from metadata filter dict.

    LangSmith API only supports exact matches, not substring or OR logic.
    Those will be handled client-side.
    """
    if not metadata_filter:
        return None

    filter_parts = []

    for key, value in metadata_filter.items():
        # Lists and substring matches must be done client-side
        if isinstance(value, list):
            continue
        if isinstance(value, str) and value.startswith("contains:"):
            continue

        # Exact match - supported by API
        filter_parts.append(
            f'and(eq(metadata_key, "{key}"), eq(metadata_value, "{value}"))'
        )

    if not filter_parts:
        return None

    if len(filter_parts) == 1:
        return filter_parts[0]

    return "and(" + ", ".join(filter_parts) + ")"


def _passes_metadata_filter(run_dict: Dict, metadata_filter: Dict) -> bool:
    """
    Apply client-side metadata filtering for patterns not supported by the API.

    Handles:
    - Substring matching (contains:)
    - OR logic (list of patterns)
    """
    metadata = run_dict.get("metadata") or {}

    for key, value in metadata_filter.items():
        # Handle list of patterns (OR logic)
        if isinstance(value, list):
            matched = False
            for pattern in value:
                if isinstance(pattern, str) and pattern.startswith("contains:"):
                    # Substring match
                    substring = pattern[9:]  # Remove 'contains:' prefix
                    if key in metadata and substring in str(metadata[key]):
                        matched = True
                        break
                else:
                    # Exact match (no prefix)
                    if key in metadata and str(metadata[key]) == str(pattern):
                        matched = True
                        break
            if not matched:
                return False

        # Handle single substring pattern
        elif isinstance(value, str) and value.startswith("contains:"):
            substring = value[9:]
            if key not in metadata:
                return False
            if substring not in str(metadata[key]):
                return False

        # Exact matches already handled by API filter

    return True


def _convert_run_to_dict(run) -> Dict:
    """Convert LangSmith run object to a clean dictionary."""
    return {
        "run_id": str(run.id),
        "trace_id": str(run.trace_id) if run.trace_id else None,
        "name": run.name,
        "start_time": run.start_time.isoformat() if run.start_time else None,
        "end_time": run.end_time.isoformat() if run.end_time else None,
        "inputs": _sanitize_for_json(run.inputs or {}),
        "outputs": _sanitize_for_json(run.outputs or {}),
        "error": run.error,
        "session_id": getattr(run, "session_id", None),
        "parent_run_id": str(run.parent_run_id)
        if getattr(run, "parent_run_id", None)
        else None,
        "root_run_id": str(run.root_run_id)
        if getattr(run, "root_run_id", None)
        else None,
        "metadata": _sanitize_for_json(getattr(run, "metadata", {})),
    }


def _sanitize_for_json(obj: Any) -> Any:
    """Recursively convert UUIDs and datetimes to JSON-serializable types."""
    if isinstance(obj, UUID):
        return str(obj)
    elif isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, dict):
        return {key: _sanitize_for_json(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [_sanitize_for_json(item) for item in obj]
    else:
        return obj


def _print_time_range(
    start_time: Optional[datetime], end_time: Optional[datetime]
) -> None:
    """Print formatted time range."""
    if start_time and end_time:
        print(f"🕐 Time range: {start_time.isoformat()} to {end_time.isoformat()}")
    elif start_time:
        print(f"🕐 Time range: {start_time.isoformat()} to now")
    else:
        print("🕐 No time constraints specified")
