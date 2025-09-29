#!/usr/bin/env python3
"""
Extract graph-level I/O data from LangSmith traces with error filtering.

Usage:
  uv run python fundamental_ocean/migration/langsmith_trace_retrieval.py --project longcut --days 1 --error-threshold 80
  uv run python fundamental_ocean/migration/langsmith_trace_retrieval.py --project longcut --metadata-filter '{"user_id": "123"}'
  uv run python fundamental_ocean/migration/langsmith_trace_retrieval.py --project longcut --save-to-db --limit 10
  uv run python fundamental_ocean/migration/langsmith_trace_retrieval.py --project longcut --metadata-filter '{"team": "research", "version": "v2"}' --save-to-db
"""

import json
import argparse
from langsmith import Client
from dotenv import load_dotenv

from fundamental_ocean.migration.langsmith_utils.batch_processor import (
    fetch_and_process_with_limit,
)
from fundamental_ocean.migration.langsmith_utils.file_saver import save_threads_to_files

load_dotenv()


def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(
        description="Extract LangSmith conversation threads"
    )
    parser.add_argument("--project", default="longcut", help="Project name")
    parser.add_argument("--days", type=int, default=1, help="Days to look back")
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

    print(
        f"🚀 Extracting conversation threads from {args.project} (threshold: {args.error_threshold}%)"
    )

    # Fetch and process with early stopping
    client = Client()
    threads = fetch_and_process_with_limit(
        client=client,
        project=args.project,
        days=args.days,
        limit=args.limit,
        metadata_filter=metadata_filter,
        error_threshold=args.error_threshold,
        save_to_db=args.save_to_db,
    )

    # Save results
    save_threads_to_files(threads, args.project)


if __name__ == "__main__":
    main()
