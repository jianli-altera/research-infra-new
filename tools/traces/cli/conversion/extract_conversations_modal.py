#!/usr/bin/env python3
"""
Extract conversations from production traces using Modal for distributed processing.

This script processes trace parquet files from GCS at scale by distributing work
across Modal workers. Each worker processes one hour of trace data.

By default, the script skips partitions that have already been successfully processed
(indicated by _SUCCESS marker files). Use --force to reprocess all partitions.

Usage:
    # Process last 30 days for longcut-web (skips already completed partitions)
    python extract_conversations_modal.py \\
        --project-name longcut-web \\
        --days 30

    # Process specific date range
    python extract_conversations_modal.py \\
        --project-name longcut-web \\
        --start-date 2024-01-01 \\
        --end-date 2024-12-31

    # Force reprocess all partitions (ignore success markers)
    python extract_conversations_modal.py \\
        --project-name longcut-web \\
        --days 30 \\
        --force

    # Dry run to see what would be processed
    python extract_conversations_modal.py \\
        --project-name longcut-web \\
        --days 30 \\
        --dry-run

    # With filtering
    python extract_conversations_modal.py \\
        --project-name longcut-web \\
        --days 7 \\
        --min-turns 3

Environment variables:
    None required - credentials are loaded from Modal secrets.
    Make sure 'googlecloud-secret' is configured in Modal dashboard with:
    - GOOGLE_ACCESS_KEY_ID
    - GOOGLE_ACCESS_KEY_SECRET

Output:
    Conversations are written to:
    gs://conversation-traces-prod/production/{project_name}/conversations/{date}/{hour}.parquet

    Success markers are written to:
    gs://conversation-traces-prod/production/{project_name}/conversations/{date}/{hour}._SUCCESS
"""

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytz


def main():
    parser = argparse.ArgumentParser(
        description="Extract conversations from production traces using Modal",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Process last 7 days from longcut-web (skips already completed)
  %(prog)s --project-name longcut-web --days 7

  # Process specific date range
  %(prog)s --project-name longcut-web --start-date 2024-06-01 --end-date 2024-06-30

  # Force reprocess all partitions
  %(prog)s --project-name longcut-web --days 30 --force

  # Dry run (show what would be processed)
  %(prog)s --project-name longcut-web --days 30 --dry-run

  # Filter to conversations with at least 3 turns
  %(prog)s --project-name longcut-web --days 7 --min-turns 3

Output:
  Conversations are written to:
  gs://conversation-traces-prod/production/{project_name}/conversations/{date}/{hour}.parquet
        """,
    )

    parser.add_argument(
        "--project-name",
        required=True,
        choices=["longcut-web", "longcut"],
        help="Project name (longcut-web or longcut)",
    )

    # Date range options
    date_group = parser.add_mutually_exclusive_group(required=True)
    date_group.add_argument(
        "--days",
        type=int,
        help="Number of days to process (counting back from today)",
    )
    date_group.add_argument(
        "--start-date",
        help="Start date in YYYY-MM-DD format (use with --end-date)",
    )

    parser.add_argument(
        "--end-date",
        help="End date in YYYY-MM-DD format (use with --start-date)",
    )

    parser.add_argument(
        "--min-turns",
        type=int,
        default=1,
        help="Minimum number of turns per conversation (default: 1)",
    )
    parser.add_argument(
        "--only-successful",
        action="store_true",
        help="Only include successful runs",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force reprocess all partitions, ignoring success markers",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=100,
        help="Maximum concurrent Modal workers (default: 100)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be processed without actually processing",
    )
    parser.add_argument(
        "--timezone",
        default="America/Los_Angeles",
        help="Timezone for date interpretation (default: America/Los_Angeles)",
    )

    args = parser.parse_args()

    # Validate date arguments
    if args.start_date and not args.end_date:
        parser.error("--end-date is required when using --start-date")

    # Parse date range
    tz = pytz.timezone(args.timezone)
    if args.days:
        now = datetime.now(tz)
        end_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
        start_dt = end_dt - timedelta(days=args.days)
    else:
        start_parts = args.start_date.split("-")
        start_dt = tz.localize(
            datetime(int(start_parts[0]), int(start_parts[1]), int(start_parts[2]))
        )
        end_parts = args.end_date.split("-")
        end_dt = tz.localize(
            datetime(int(end_parts[0]), int(end_parts[1]), int(end_parts[2]))
        )

    # Import orchestrator (this triggers Modal app registration)
    try:
        from tools.traces.modal.orchestrator import run_extraction
    except ImportError:
        # Try relative import if running from tools/traces directory
        sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))
        from tools.traces.modal.orchestrator import run_extraction

    # Run extraction
    results = run_extraction(
        project_name=args.project_name,
        start_date=start_dt,
        end_date=end_dt,
        min_turns=args.min_turns,
        only_successful=args.only_successful,
        force=args.force,
        max_workers=args.max_workers,
        dry_run=args.dry_run,
    )

    # Print summary
    if args.dry_run:
        print(f"\n[DRY RUN] Would process {results['hours_to_process']} hours")
    else:
        if results.get("failed_hours", 0) > 0:
            print(f"\nWarning: {results['failed_hours']} hours failed to process")
            print("Run again to retry failed hours (they have no _SUCCESS marker)")
            sys.exit(1)

    sys.exit(0)


if __name__ == "__main__":
    main()
