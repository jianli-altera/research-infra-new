#!/usr/bin/env python3
"""
Benchmark-related utility functions for retrieving and processing benchmark data.
"""

import re
from typing import Optional, Dict
from fundamental_ocean.migration.programmatic_migration_utils.gcs_benchmark_utils import (
    find_task_run_folders,
)
from fundamental_ocean.migration.utils.gcs_utils import read_json_from_gcs


def extract_run_pattern(run_id: str) -> Optional[str]:
    """
    Extract the run pattern from a full run ID.

    Example:
        "8e4d9a6b_run_20251001_062401_0" -> "run_20251001_062401"

    Args:
        run_id: Full run ID string

    Returns:
        The run pattern (e.g., "run_20251001_062401") or None if not found
    """
    # Match the run pattern, excluding the last _{idx}
    match = re.search(r"(run_\d{8}_\d{6})(?:_\d+)?$", run_id)
    if match:
        return match.group(1)
    return None


def get_benchmark_run_info(
    bucket_name: str, benchmark_id: str
) -> Optional[Dict[str, Optional[str]]]:
    """
    Get the run pattern and timestamp from a benchmark folder by reading one metadata.json.

    Flow:
    1. Look in shortcut_bg_task/benchmark_runs/{benchmark_id}/
    2. Find a task run folder containing metadata.json
    3. Extract run_id from metadata (e.g., "8e4d9a6b_run_20251001_062401_0")
    4. Extract the run pattern (e.g., "run_20251001_062401")
    5. Extract timestamp to narrow search window

    Args:
        bucket_name: GCS bucket name (shortcut_bg_task)
        benchmark_id: Benchmark folder ID (e.g., "benchmark_20251001_172652_9a1d854a")

    Returns:
        Dict with 'run_pattern' and 'timestamp' or None if not found
    """
    benchmark_folder = f"benchmark_runs/{benchmark_id}"

    print(f"🔍 Looking for metadata in {benchmark_folder}")

    # Find task run folders
    run_folders = find_task_run_folders(bucket_name, benchmark_folder)

    if not run_folders:
        print(f"❌ No task run folders found in {benchmark_folder}")
        return None

    # Get the first metadata file
    first_run = run_folders[0]
    print(f"📄 Reading metadata from: {first_run['metadata_path']}")

    # Read full metadata to get both run_id and timestamp
    metadata = read_json_from_gcs(bucket_name, first_run["metadata_path"])
    if not metadata:
        print("❌ Could not read metadata")
        return None

    run_id = metadata.get("run_id")
    if not run_id:
        print("❌ No run_id found in metadata")
        return None

    print(f"📍 Found run_id: {run_id}")

    # Extract run pattern
    run_pattern = extract_run_pattern(run_id)

    if not run_pattern:
        print(f"❌ Could not extract run pattern from: {run_id}")
        return None

    print(f"✅ Extracted run pattern: {run_pattern}")

    # Extract timestamp if available
    timestamp = metadata.get("timestamp")
    if timestamp:
        print(f"🕐 Found timestamp: {timestamp}")

    return {"run_pattern": run_pattern, "timestamp": timestamp}


def check_benchmark_exists(ocean, benchmark_id: str) -> bool:
    """
    Check if a benchmark_run_id already exists in the database.

    Args:
        ocean: Ocean instance
        benchmark_id: Benchmark ID to check

    Returns:
        True if benchmark exists, False otherwise
    """
    print("\n🔍 Checking if benchmark already exists in database...")

    try:
        # Build filter
        filter_str = f"t.benchmark_run_id = '{benchmark_id}'"

        # Parse filter condition
        where_clause, having_clause = ocean.db.parse_filter_condition(filter_str)

        # Execute query
        existing_results = ocean.db.query_executions(
            where_clause=where_clause,
            having_clause=having_clause,
            limit=1,  # We just need to know if any exist
            exclude_fields=[],
        )

        if existing_results:
            print(f"\n⚠️  Benchmark '{benchmark_id}' already exists in database!")

            # Show full summary
            all_results = ocean.db.query_executions(
                where_clause=where_clause,
                having_clause=having_clause,
                limit=None,
                exclude_fields=[],
            )

            print(f"   Found {len(all_results)} execution(s)")
            ocean.db.print_query_summary(
                "executions", all_results, filter_str, None, []
            )

            print("\n✅ Skipping import - benchmark already exists in database")
            return True
        else:
            print("✅ Benchmark not found in database, proceeding with import...")
            return False

    except Exception as e:
        print(f"⚠️  Error checking existing data: {e}")
        # Continue anyway - better to try importing than to fail completely
        return False


def show_benchmark_summary(ocean, benchmark_id: str):
    """
    Show a summary of imported executions for a benchmark.

    Args:
        ocean: Ocean instance
        benchmark_id: Benchmark ID to summarize
    """
    print("\n📊 Running query to show...")

    try:
        # Build filter
        filter_str = f"t.benchmark_run_id = '{benchmark_id}'"

        # Parse filter condition
        where_clause, having_clause = ocean.db.parse_filter_condition(filter_str)

        # Execute query
        results = ocean.db.query_executions(
            where_clause=where_clause,
            having_clause=having_clause,
            limit=None,
            exclude_fields=[],
        )

        # Print summary
        ocean.db.print_query_summary("executions", results, filter_str, None, [])

    except Exception as e:
        print(f"⚠️  Error running query summary: {e}")
        import traceback

        traceback.print_exc()
