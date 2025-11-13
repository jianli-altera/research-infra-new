#!/usr/bin/env python3
"""
Script to fetch LangSmith traces for a specific benchmark ID using a two-stage approach.

Stage 1: Fetch root runs to discover trace IDs
Stage 2: Parallel fetch all runs for each trace

Usage:
    python fetch_langsmith_traces.py
"""

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Dict, List, Set, Tuple

from langsmith import Client


def fetch_root_runs(
    client: Client,
    benchmark_id: str,
    start_time: datetime,
    end_time: datetime,
    project_name: str,
) -> Tuple[List[Dict], Set[str]]:
    """
    Stage 1: Fetch root runs to discover trace IDs.

    Args:
        client: LangSmith client
        benchmark_id: Benchmark ID to filter by
        start_time: Start time for the search
        end_time: End time for the search
        project_name: LangSmith project name

    Returns:
        Tuple of (root_runs, trace_ids)
    """
    # Build filter for root runs with matching client_id
    filter_query = (
        f'and(eq(metadata_key, "client_id"), like(metadata_value, "%{benchmark_id}%"))'
    )

    print("📥 Stage 1: Fetching root runs to discover traces...")
    print(f"   Filter: {filter_query}")

    trace_ids = set()

    try:
        run_iterator = client.list_runs(
            project_name=project_name,
            start_time=start_time,
            end_time=end_time,
            filter=filter_query,
            is_root=True,  # Only fetch root runs
            select=["trace_id"],
        )

        for run in run_iterator:
            trace_id = str(run.trace_id) if run.trace_id else None
            if trace_id:
                trace_ids.add(trace_id)

        print(f"✅ Found {len(trace_ids)} traces")
        return trace_ids

    except Exception as e:
        print(f"❌ Error fetching root runs: {e}")
        raise


def fetch_trace_runs(
    trace_id: str, project_name: str, client: Client, max_retries: int = 3
) -> Tuple[str, List[Dict]]:
    """
    Fetch all runs for a specific trace_id with retry logic for rate limits.

    Args:
        trace_id: The trace ID to fetch
        project_name: LangSmith project name
        client: LangSmith client
        max_retries: Maximum number of retries for rate limit errors

    Returns:
        Tuple of (trace_id, list of run dictionaries)
    """
    for attempt in range(max_retries):
        try:
            runs = []
            run_iterator = client.list_runs(
                project_name=project_name, trace_id=trace_id
            )

            for run in run_iterator:
                run_data = {
                    "run_id": str(run.id),
                    "trace_id": str(run.trace_id) if run.trace_id else None,
                    "name": run.name,
                    "run_type": run.run_type if hasattr(run, "run_type") else None,
                    "start_time": run.start_time.isoformat()
                    if run.start_time
                    else None,
                    "end_time": run.end_time.isoformat() if run.end_time else None,
                    "status": run.status if hasattr(run, "status") else None,
                    "error": run.error,
                    "parent_run_id": str(run.parent_run_id)
                    if hasattr(run, "parent_run_id") and run.parent_run_id
                    else None,
                    "metadata": run.metadata if hasattr(run, "metadata") else {},
                    "inputs": run.inputs or {},
                    "outputs": run.outputs or {},
                }
                runs.append(run_data)

            # Sort runs by start_time (and end_time as secondary sort)
            runs.sort(key=lambda r: (r["start_time"] or "", r["end_time"] or ""))

            return trace_id, runs

        except Exception as e:
            error_str = str(e).lower()
            is_rate_limit = (
                "429" in error_str
                or "rate limit" in error_str
                or "too many requests" in error_str
            )

            if is_rate_limit and attempt < max_retries - 1:
                # Exponential backoff: 2^attempt seconds (2s, 4s, 8s)
                wait_time = 2 ** (attempt + 1)
                print(
                    f"   ⚠️  Rate limit hit for trace {trace_id[:8]}... Retrying in {wait_time}s (attempt {attempt + 1}/{max_retries})"
                )
                time.sleep(wait_time)
                continue
            else:
                if is_rate_limit:
                    print(
                        f"   ❌ Rate limit retry exhausted for trace {trace_id[:8]}..."
                    )
                else:
                    print(f"   ⚠️  Error fetching trace {trace_id[:8]}...: {e}")
                return trace_id, []

    return trace_id, []


def fetch_traces_parallel(
    client: Client,
    trace_ids: Set[str],
    project_name: str,
    max_workers: int = 5,
    delay_between_requests: float = 0.1,
) -> Dict[str, List[Dict]]:
    """
    Stage 2: Fetch all runs for each trace in parallel with rate limiting.

    Args:
        client: LangSmith client
        trace_ids: Set of trace IDs to fetch
        project_name: LangSmith project name
        max_workers: Maximum number of parallel workers (default: 5, reduced for rate limits)
        delay_between_requests: Delay in seconds between starting new requests (default: 0.1s)

    Returns:
        Dictionary mapping trace_id to list of runs
    """
    print(
        f"\n📥 Stage 2: Fetching complete traces in parallel (max_workers={max_workers}, delay={delay_between_requests}s)..."
    )

    traces = {}
    completed = 0
    failed = 0
    total = len(trace_ids)

    trace_ids_list = list(trace_ids)

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_trace = {}

        # Submit tasks with delay to avoid overwhelming the API
        for i, trace_id in enumerate(trace_ids_list):
            future = executor.submit(fetch_trace_runs, trace_id, project_name, client)
            future_to_trace[future] = trace_id

            # Add small delay between submissions to rate limit ourselves
            if i < len(trace_ids_list) - 1:  # Don't delay after last submission
                time.sleep(delay_between_requests)

        # Process as they complete
        for future in as_completed(future_to_trace):
            trace_id = future_to_trace[future]
            try:
                fetched_trace_id, runs = future.result()
                if runs:
                    traces[fetched_trace_id] = runs
                    completed += 1
                else:
                    failed += 1

                # Progress update (only every 10 traces to reduce noise)
                processed = completed + failed
                if processed % 10 == 0 or processed == total:
                    print(
                        f"   Progress: {processed}/{total} traces ({100 * processed // total}%) - "
                        f"✅ {completed} success, ❌ {failed} failed"
                    )

            except Exception as e:
                failed += 1
                print(f"   ❌ Exception for trace {trace_id[:8]}...: {e}")

    print(f"\n✅ Completed: {completed}/{total} traces fetched successfully")
    if failed:
        print(f"   ⚠️  {failed} traces failed to fetch")

    return traces


def fetch_traces_for_benchmark(
    benchmark_id: str,
    start_time: datetime,
    end_time: datetime,
    project_name: str = "longcut-benchmark",
    output_file: str = None,
    max_workers: int = 10,
):
    """
    Fetch LangSmith traces for a specific benchmark ID using two-stage approach.

    Args:
        benchmark_id: The benchmark ID (e.g., "benchmark_20251112_071952_6a1abc9b")
        start_time: Start time for the search window
        end_time: End time for the search window
        project_name: LangSmith project name (default: "longcut-benchmark")
        output_file: Optional path to save results as JSON
        max_workers: Maximum parallel workers for stage 2 (default: 10)

    Returns:
        Tuple of (all_runs, traces_dict, root_runs)
    """
    # Initialize LangSmith client
    print("🔧 Initializing LangSmith client...")
    client = Client(api_key=os.getenv("LANGSMITH_API_KEY"))

    print(f"\n📦 Fetching traces for benchmark: {benchmark_id}")
    print(f"🕐 Time range: {start_time.isoformat()} to {end_time.isoformat()}")
    print(f"📋 Project: {project_name}")
    print()

    # Stage 1: Fetch root runs to get trace IDs
    stage1_start = time.perf_counter()
    trace_ids = fetch_root_runs(
        client, benchmark_id, start_time, end_time, project_name
    )
    stage1_elapsed = time.perf_counter() - stage1_start
    print(f"⏱️  Stage 1 completed in {stage1_elapsed:.2f} seconds")

    if not trace_ids:
        print("⚠️  No traces found for this benchmark")
        return [], {}, []

    # Stage 2: Parallel fetch all runs for each trace
    trace_ids = list(trace_ids)[:10]
    traces = fetch_traces_parallel(client, trace_ids, project_name, max_workers)

    # Flatten all runs
    all_runs = []
    for trace_runs in traces.values():
        all_runs.extend(trace_runs)

    # Build trace metadata dictionary
    trace_metadata = {}
    for trace_id, trace_runs in traces.items():
        client_ids = set()
        for run in trace_runs:
            if "client_id" in run.get("metadata", {}):
                client_ids.add(run["metadata"]["client_id"])

        trace_metadata[trace_id] = {
            "num_runs": len(trace_runs),
            "client_ids": list(sorted(client_ids)) if client_ids else [],
        }

    # Print summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Total traces: {len(traces)}")
    print(f"Total runs: {len(all_runs)}")

    # Save to directory structure if requested
    if output_file:
        # Create benchmark_traces directory if it doesn't exist
        base_dir = "benchmark_traces"
        os.makedirs(base_dir, exist_ok=True)

        # Create benchmark-specific directory inside benchmark_traces
        benchmark_dir = os.path.join(base_dir, benchmark_id)
        os.makedirs(benchmark_dir, exist_ok=True)
        print(f"\n💾 Saving results to directory: {benchmark_dir}/")

        # Save metadata.json with summary information
        metadata = {
            "benchmark_id": benchmark_id,
            "project_name": project_name,
            "fetch_time": datetime.now(timezone.utc).isoformat(),
            "total_traces": len(traces),
            "total_runs": len(all_runs),
            "traces": trace_metadata,
        }
        metadata_path = os.path.join(benchmark_dir, "metadata.json")
        with open(metadata_path, "w") as f:
            json.dump(metadata, f, indent=2, default=str)
        print(f"   ✅ Saved metadata: {metadata_path}")

        # Save each trace in a separate file
        traces_saved = 0
        for trace_id, trace_runs in traces.items():
            # Use trace_id as filename (safe for filesystem)
            trace_filename = f"trace_{trace_id}.json"
            trace_path = os.path.join(benchmark_dir, trace_filename)

            trace_data = {
                "trace_id": trace_id,
                "total_runs": len(trace_runs),
                "runs": trace_runs,
            }

            with open(trace_path, "w") as f:
                json.dump(trace_data, f, indent=2, default=str)
            traces_saved += 1

        print(f"   ✅ Saved {traces_saved} trace files")
        print(f"\n📁 Complete! All data saved to: {benchmark_dir}/")

    return all_runs, traces


def main():
    """Main entry point."""
    # Configuration
    benchmark_id = "benchmark_20251112_071952_6a1abc9b"

    # Set time window around the benchmark timestamp
    # The benchmark was created at 2025-11-12 07:19:52
    # Let's search from 07:00 to 10:00 to capture all related traces
    start_time = datetime(2025, 11, 12, 7, 0, 0, tzinfo=timezone.utc)
    end_time = datetime(2025, 11, 12, 10, 0, 0, tzinfo=timezone.utc)

    # Project name
    project_name = "longcut-staging"

    # Output file
    output_file = f"{benchmark_id}_traces.json"

    # Max parallel workers for stage 2 (reduced to 5 to avoid rate limits)
    max_workers = 5

    # Check for API key
    if not os.getenv("LANGSMITH_API_KEY") and not os.getenv("LANGCHAIN_API_KEY"):
        print(
            "❌ Error: LANGSMITH_API_KEY or LANGCHAIN_API_KEY environment variable not set"
        )
        print("   Set it with: export LANGSMITH_API_KEY='your-api-key'")
        return 1

    # Fetch traces
    try:
        fetch_traces_for_benchmark(
            benchmark_id=benchmark_id,
            start_time=start_time,
            end_time=end_time,
            project_name=project_name,
            output_file=output_file,
            max_workers=max_workers,
        )

        print("\n" + "=" * 80)
        print("✅ SUCCESS - Traces fetched successfully!")
        print("=" * 80)

        return 0

    except Exception as e:
        print(f"\n❌ FAILED: {e}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
