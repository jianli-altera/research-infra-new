#!/usr/bin/env python3
"""
Incremental batch processing for LangSmith traces with early stopping.
"""

from typing import Dict, List
from langsmith import Client

from .langsmith_fetcher import fetch_runs_generator
from .thread_processor import process_runs_batch_to_threads


def fetch_and_process_with_limit(
    client: Client,
    project: str,
    days: int = 1,
    limit: int | None = None,
    metadata_filter: Dict | None = None,
    error_threshold: float = 80.0,
) -> Dict[str, List[Dict]]:
    """
    Fetch runs in batches and process them incrementally, stopping early when limit is reached.
    
    This is much more efficient than the old approach that fetched ALL runs first.
    """
    all_threads = {}
    total_runs_processed = 0
    
    print(f"🎯 Target: {limit if limit else 'unlimited'} conversation threads")
    
    # Process batches incrementally
    for batch_runs in fetch_runs_generator(client, project, days, metadata_filter):
        total_runs_processed += len(batch_runs)
        
        # Process this batch into threads
        batch_threads = process_runs_batch_to_threads(batch_runs, error_threshold)
        
        # Add new threads to our collection
        for trace_id, thread_runs in batch_threads.items():
            if trace_id not in all_threads:  # Avoid duplicates
                all_threads[trace_id] = thread_runs
        
        print(f"📊 Batch processed: +{len(batch_threads)} threads (total: {len(all_threads)} threads from {total_runs_processed} runs)")
        
        # Check if we've reached our limit
        if limit and len(all_threads) >= limit:
            print(f"🎯 Reached target limit of {limit} threads - stopping early!")
            # Sort by trace_id for consistent ordering, then take first N
            limited_threads = dict(list(sorted(all_threads.items()))[:limit])
            print(f"📏 Returning {len(limited_threads)} threads (from {len(all_threads)} total found)")
            return limited_threads
    
    print(f"✅ Processing complete: {len(all_threads)} conversation threads from {total_runs_processed} runs")
    return all_threads
