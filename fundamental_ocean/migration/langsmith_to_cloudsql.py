#!/usr/bin/env python3
"""
Extract graph-level I/O data from LangSmith traces with error filtering.

Usage:
  # Basic usage with days and error threshold
  uv run python fundamental_ocean/migration/langsmith_to_cloudsql.py --project longcut-benchmark --days 1 --error-threshold 80

  # Query last 3 hours
  uv run python fundamental_ocean/migration/langsmith_to_cloudsql.py --project longcut --hours 3

  # Exact match on metadata field
  uv run python fundamental_ocean/migration/langsmith_export/langsmith_to_cloudsql.py --project longcut --metadata-filter '{"user_id": "123"}'

  # Substring match on metadata field (using contains: prefix)
  uv run python fundamental_ocean/migration/langsmith_export/langsmith_to_cloudsql.py --project longcut --metadata-filter '{"client_id": "contains:run_20250929_211505"}' --save-to-db

  # Query last 3 hours with substring match on client_id
  uv run python fundamental_ocean/migration/langsmith_export/langsmith_to_cloudsql.py --project longcut --hours 3 --metadata-filter '{"client_id": "contains:run_20250929_211505"}' --save-to-db

  # Multiple filters (exact match on version, substring match on client_id)
  uv run python fundamental_ocean/migration/langsmith_export/langsmith_to_cloudsql.py --project longcut-benchmark --metadata-filter '{"client_id": "contains:run_20250929_211505", "version": "v2"}' --save-to-db

  # Save to database with limit
  uv run python fundamental_ocean/migration/langsmith_export/langsmith_to_cloudsql.py --project longcut --save-to-db --limit 10

  # Save to database only, skip local file saving (useful for Modal)
  uv run python fundamental_ocean/migration/langsmith_to_cloudsql.py --project longcut-benchmark --save-to-db --skip-local-save
"""

import argparse
import json
from datetime import datetime, timedelta

from dotenv import load_dotenv  # type: ignore
from langsmith import Client  # type: ignore

from fundamental_ocean.migration.langsmith_export.langsmith_utils.batch_processor import (
    fetch_and_process_with_limit,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.file_saver import (
    save_threads_to_files,
)

load_dotenv()


def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(
        description="Extract LangSmith conversation threads"
    )
    parser.add_argument("--project", default="longcut", help="Project name")
    parser.add_argument("--days", type=float, default=0.1, help="Days to look back")
    parser.add_argument(
        "--hours", type=float, help="Hours to look back (overrides --days if specified)"
    )
    parser.add_argument(
        "--limit", type=int, help="Max number of traces to return in final output"
    )
    parser.add_argument(
        "--error-threshold",
        type=float,
        default=80.0,
        help="Error percentage threshold (default: 80%%)",
    )
    parser.add_argument(
        "--metadata-filter",
        type=str,
        help='Metadata filter as JSON string, e.g. \'{"user_id": "123", "team": "research"}\'',
    )
    parser.add_argument(
        "--save-to-db",
        action="store_true",
        help="Save traces to PostgreSQL database in addition to files",
    )
    parser.add_argument(
        "--skip-local-save",
        action="store_true",
        help="Skip saving traces to local files (useful when running in Modal)",
    )
    args = parser.parse_args()

    # Parse metadata filter
    metadata_filter = None
    if args.metadata_filter:
        try:
            metadata_filter = json.loads(args.metadata_filter)
            print(f"🔍 Applying metadata filter: {metadata_filter}")
        except json.JSONDecodeError:
            print(f"❌ Invalid metadata filter JSON: {args.metadata_filter}")
            return

    # Calculate start and end times from days/hours parameter
    end_time = datetime.now()
    start_time = None

    if args.hours is not None:
        start_time = end_time - timedelta(hours=args.hours)
        print(f"⏰ Using hours parameter: {args.hours} hours")
        print(f"🕒 Time window: {start_time.isoformat()} to {end_time.isoformat()}")
    elif args.days != 0:  # 0 means fetch all
        start_time = end_time - timedelta(days=args.days)
        print(f"📅 Using days parameter: {args.days} days")
        print(f"🕒 Time window: {start_time.isoformat()} to {end_time.isoformat()}")
    else:
        print("🌐 Fetching all traces (no time limit)")

    print(
        f"🚀 Extracting conversation threads from {args.project} (threshold: {args.error_threshold}%)"
    )

    # Fetch and process with early stopping
    client = Client()

    threads = fetch_and_process_with_limit(
        client=client,
        project=args.project,
        start_time=start_time,
        end_time=end_time,
        limit=args.limit,
        metadata_filter=metadata_filter,
        error_threshold=args.error_threshold,
        save_to_db=args.save_to_db,
    )

    # Save results to local files if not skipped
    if not args.skip_local_save:
        save_threads_to_files(threads, args.project)
    else:
        print("📦 Skipping local file save (--skip-local-save flag set)")


if __name__ == "__main__":
    main()
