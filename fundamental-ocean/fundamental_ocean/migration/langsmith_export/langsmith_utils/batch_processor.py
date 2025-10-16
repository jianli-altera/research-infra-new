#!/usr/bin/env python3
"""
Incremental batch processing for LangSmith traces with early stopping.
"""

from datetime import datetime
from typing import Dict, List
from langsmith import Client  # type: ignore

from fundamental_ocean.migration.langsmith_export.langsmith_utils.langsmith_fetcher import (
    fetch_runs_generator,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.thread_processor import (
    process_runs_batch_to_threads,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.langsmith_helpers import (
    save_langsmith_threads_to_db,
)


def fetch_and_process_with_limit(
    client: Client,
    project: str,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int | None = None,
    metadata_filter: Dict | None = None,
    error_threshold: float = 80.0,
    save_to_db: bool = False,
) -> Dict[str, List[Dict]]:
    """
    Fetch runs in batches and process them incrementally, stopping early when limit is reached.

    This is much more efficient than the old approach that fetched ALL runs first.
    """
    all_threads = {}
    total_runs_processed = 0

    print(f"🎯 Target: {limit if limit else 'unlimited'} conversation threads")
    if save_to_db:
        print("💾 Database saving enabled")

    # Process batches incrementally
    for batch_runs in fetch_runs_generator(
        client, project, start_time, end_time, metadata_filter
    ):
        total_runs_processed += len(batch_runs)

        # Process this batch into threads
        batch_threads = process_runs_batch_to_threads(batch_runs, error_threshold)

        # Add new threads to our collection and optionally save to DB
        new_threads = {}
        for trace_id, thread_runs in batch_threads.items():
            if trace_id not in all_threads:  # Avoid duplicates
                all_threads[trace_id] = thread_runs
                new_threads[trace_id] = thread_runs

        # Save new threads to database if enabled (using filtered data)
        if save_to_db and new_threads:
            save_langsmith_threads_to_db(new_threads)

        print(
            f"📊 Batch processed: +{len(batch_threads)} threads (total: {len(all_threads)} threads from {total_runs_processed} runs)"
        )

        # Check if we've reached our limit
        if limit and len(all_threads) >= limit:
            print(f"🎯 Reached target limit of {limit} threads - stopping early!")
            # Sort by trace_id for consistent ordering, then take first N
            limited_threads = dict(list(sorted(all_threads.items()))[:limit])
            print(
                f"📏 Returning {len(limited_threads)} threads (from {len(all_threads)} total found)"
            )
            return limited_threads

    print(
        f"✅ Processing complete: {len(all_threads)} conversation threads from {total_runs_processed} runs"
    )

    return all_threads
