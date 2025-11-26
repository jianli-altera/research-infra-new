#!/usr/bin/env python3
"""
Extract conversations from production traces by finding chat chains.

This script processes production traces from GCS Parquet files. It extracts
conversations from "chat" chain runs, which contain the full conversation history
(system, user, assistant, and tool messages). Each trace typically has multiple
chat chains representing the conversation's evolution.

Key insight: Chat chains contain the FULL conversation (100+ messages), while
LLM runs only contain the system prompt. We extract from chat chains and use
the maximal sequence algorithm to find the longest conversation paths.

Usage:
    # Extract from longcut-web (last 7 days)
    python extract_production_conversations.py \
        --project-name longcut-web \
        --output production_conversations.jsonl \
        --days 7

    # Extract specific date range to Parquet
    python extract_production_conversations.py \
        --project-name longcut-web \
        --start-date 2025-11-01 \
        --end-date 2025-11-30 \
        --output conversations.parquet \
        --format parquet

    # Extract with filtering
    python extract_production_conversations.py \
        --project-name longcut-web \
        --days 7 \
        --output conversations.jsonl \
        --min-turns 3 \
        --only-successful \
        --compress
"""

import argparse
import gzip
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

import duckdb
import pandas as pd
import pytz

# Import shared extraction logic from core module
from tools.traces.core.conversation_extraction import (
    calculate_statistics,
    conversations_to_parquet_rows,
    extract_conversations_from_dataframe,
)


def load_production_traces_duckdb(
    project_name: str,
    bucket: str,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    access_key: Optional[str] = None,
    secret_key: Optional[str] = None,
    limit_hours: Optional[int] = None,
) -> pd.DataFrame:
    """
    Load production traces from GCS using DuckDB (efficient, no download).

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        bucket: GCS bucket name
        start_date: Start date in PST timezone (production paths are in PST)
        end_date: End date in PST timezone (production paths are in PST)
        access_key: GCS HMAC access key
        secret_key: GCS HMAC secret key
        limit_hours: Optional limit on number of hours to process (for testing)
    """
    import os

    access_key = access_key or os.getenv("GCS_ACCESS_KEY_ID")
    secret_key = secret_key or os.getenv("GCS_SECRET_ACCESS_KEY")

    if not access_key or not secret_key:
        raise ValueError(
            "GCS credentials required (GCS_ACCESS_KEY_ID and GCS_SECRET_ACCESS_KEY)"
        )

    print(f"📥 Loading traces from gs://{bucket}/production/{project_name}...")

    # Create DuckDB connection
    con = duckdb.connect(":memory:")

    # Configure for GCS
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)

    # Build list of specific hour directories to scan (more efficient than **/*)
    hour_paths = []
    if start_date and end_date:
        current = start_date.replace(minute=0, second=0, microsecond=0)
        hours_processed = 0
        while current < end_date:
            if limit_hours and hours_processed >= limit_hours:
                print(f"  ⚠️  Limited to first {limit_hours} hours for testing")
                break

            # Format: 2025-11-10_11-12 (hour range in PST)
            hour_str = current.strftime("%Y-%m-%d_%H-")
            next_hour = (current.hour + 1) % 24
            hour_str += f"{next_hour:02d}"

            hour_path = (
                f"s3://{bucket}/production/{project_name}/{hour_str}/**/*.parquet"
            )
            hour_paths.append(hour_path)

            current = current + timedelta(hours=1)
            hours_processed += 1

        print(f"  📁 Scanning {len(hour_paths)} hour directories...")
        print("\n  Hour paths to scan:")
        for i, path in enumerate(hour_paths, 1):
            print(f"    {i}. {path}")
        print()

        # Read from specific hour directories only
        s3_paths = ", ".join([f"'{p}'" for p in hour_paths])
        query = f"SELECT * FROM read_parquet([{s3_paths}])"
    else:
        # Fallback to full scan (not recommended for large datasets)
        s3_path = f"s3://{bucket}/production/{project_name}/**/*.parquet"
        query = f"SELECT * FROM read_parquet('{s3_path}')"
        print("  ⚠️  No date range specified, scanning all data (slow!)")

    # Execute query
    df = con.execute(query).fetchdf()
    con.close()

    print(f"  ✓ Loaded {len(df)} runs from {df['trace_id'].nunique()} traces")

    return df


def save_to_jsonl(conversations: List[Dict], output_path: Path, compress: bool = False):
    """Save conversations to JSONL format (optionally compressed)."""
    if compress and not str(output_path).endswith(".gz"):
        output_path = Path(str(output_path) + ".gz")

    open_func = gzip.open if compress else open
    mode = "wt" if compress else "w"

    with open_func(output_path, mode) as f:
        for conv in conversations:
            f.write(json.dumps(conv) + "\n")

    size_mb = output_path.stat().st_size / 1024 / 1024
    print(
        f"  ✓ Saved {len(conversations)} conversations to {output_path} ({size_mb:.2f} MB)"
    )


def save_to_parquet(conversations: List[Dict], output_path: Path):
    """Save conversations to Parquet format for efficient analysis."""
    # Use shared function to convert to rows
    rows = conversations_to_parquet_rows(conversations)

    # Convert to DataFrame and save
    df = pd.DataFrame(rows)
    df.to_parquet(output_path, compression="snappy", index=False)

    size_mb = output_path.stat().st_size / 1024 / 1024
    print(
        f"  ✓ Saved {len(conversations)} conversations ({len(rows)} turns) to {output_path} ({size_mb:.2f} MB)"
    )


def extract_production_conversations(
    project_name: str,
    output_path: str,
    format: str = "jsonl",
    days: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    min_turns: Optional[int] = None,
    only_successful: bool = False,
    compress: bool = False,
    bucket: str = "langsmith-traces-prod",
    timezone_str: str = "America/Los_Angeles",
    limit_hours: Optional[int] = None,
):
    """
    Extract conversations from production traces.

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        output_path: Output file path (extension added based on format)
        format: Output format ('jsonl', 'parquet', or 'both')
        days: Number of days to extract (counting back from today)
        start_date: Start date (YYYY-MM-DD) if not using days
        end_date: End date (YYYY-MM-DD) if not using days
        min_turns: Minimum number of turns per conversation
        only_successful: Only include successful conversations
        compress: Whether to gzip compress JSONL output
        bucket: GCS bucket name
        timezone_str: Timezone for date interpretation
        limit_hours: Limit number of hours to process (for testing)
    """
    print("=" * 80)
    print("PRODUCTION CONVERSATION EXTRACTION")
    print("=" * 80)
    print(f"Project: {project_name}")
    print(f"Format: {format}")
    print()

    # Parse date range
    tz = pytz.timezone(timezone_str)
    if days:
        now = datetime.now(tz)
        end_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
        start_dt = end_dt - timedelta(days=days)
    elif start_date and end_date:
        start_parts = start_date.split("-")
        start_dt = tz.localize(
            datetime(int(start_parts[0]), int(start_parts[1]), int(start_parts[2]))
        )
        end_parts = end_date.split("-")
        end_dt = tz.localize(
            datetime(int(end_parts[0]), int(end_parts[1]), int(end_parts[2]))
        )
    else:
        raise ValueError(
            "Either --days or both --start-date and --end-date must be provided"
        )

    print(f"Date range: {start_dt.date()} to {end_dt.date()} ({timezone_str})")
    print()

    # Load production traces from GCS using DuckDB
    # Note: Production bucket paths are in PST timezone, so pass PST datetime
    df = load_production_traces_duckdb(
        project_name=project_name,
        bucket=bucket,
        start_date=start_dt,  # Keep PST timezone for path building
        end_date=end_dt,  # Keep PST timezone for path building
        limit_hours=limit_hours,
    )

    # Extract conversations using shared extraction logic
    print(f"\n🔍 Extracting conversations from {df['trace_id'].nunique()} traces...")
    all_conversations = extract_conversations_from_dataframe(
        df=df,
        min_turns=min_turns,
        only_successful=only_successful,
    )

    print(f"  ✓ Extracted {len(all_conversations)} conversations")

    if len(all_conversations) == 0:
        print("\n⚠️  No conversations remain after filtering")
        return

    # Calculate statistics using shared function
    stats = calculate_statistics(all_conversations)

    print("\n📊 Statistics:")
    print(f"  Total conversations: {stats['total_conversations']}")
    print(f"  Total turns: {stats['total_turns']}")
    print(f"  Average turns per conversation: {stats['avg_turns']:.1f}")
    if stats["total_tokens"] > 0:
        print(f"  Total tokens: {stats['total_tokens']:,}")
    if stats["total_cost"] > 0:
        print(f"  Total cost: ${stats['total_cost']:.4f}")

    # Save output
    print("\n💾 Saving output...")
    output_base = Path(output_path)

    if format in ["jsonl", "both"]:
        jsonl_path = output_base.with_suffix(".jsonl")
        save_to_jsonl(all_conversations, jsonl_path, compress=compress)

    if format in ["parquet", "both"]:
        parquet_path = output_base.with_suffix(".parquet")
        save_to_parquet(all_conversations, parquet_path)

    print()
    print("=" * 80)
    print("✅ EXTRACTION COMPLETE")
    print("=" * 80)


def main():
    parser = argparse.ArgumentParser(
        description="Extract conversations from production traces",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Extract last 7 days from longcut-web
  %(prog)s \\
    --project-name longcut-web \\
    --days 7 \\
    --output production_conversations.jsonl

  # Extract specific date range to Parquet
  %(prog)s \\
    --project-name longcut-web \\
    --start-date 2025-11-01 \\
    --end-date 2025-11-30 \\
    --output conversations.parquet \\
    --format parquet

  # Extract with filtering and compression
  %(prog)s \\
    --project-name longcut \\
    --days 30 \\
    --output conversations.jsonl \\
    --min-turns 3 \\
    --only-successful \\
    --compress

Environment variables:
  GCS_ACCESS_KEY_ID      Required: GCS HMAC Access ID
  GCS_SECRET_ACCESS_KEY  Required: GCS HMAC Secret
        """,
    )

    parser.add_argument(
        "--project-name",
        required=True,
        help="Project name (e.g., longcut-web, longcut)",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output file path (extension added based on format)",
    )
    parser.add_argument(
        "--format",
        choices=["jsonl", "parquet", "both"],
        default="jsonl",
        help="Output format (default: jsonl)",
    )

    # Date range options
    date_group = parser.add_mutually_exclusive_group(required=True)
    date_group.add_argument(
        "--days",
        type=int,
        help="Number of days to extract (counting back from today)",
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
        help="Minimum number of turns per conversation",
    )
    parser.add_argument(
        "--only-successful",
        action="store_true",
        help="Only include successful conversations",
    )
    parser.add_argument(
        "--compress",
        action="store_true",
        help="Compress JSONL output with gzip",
    )
    parser.add_argument(
        "--bucket",
        default="langsmith-traces-prod",
        help="GCS bucket name (default: langsmith-traces-prod)",
    )
    parser.add_argument(
        "--timezone",
        default="America/Los_Angeles",
        help="Timezone for date interpretation (default: America/Los_Angeles)",
    )
    parser.add_argument(
        "--limit-hours",
        type=int,
        help="Limit number of hours to process (for testing/debugging)",
    )

    args = parser.parse_args()

    # Validate date arguments
    if args.start_date and not args.end_date:
        parser.error("--end-date is required when using --start-date")

    extract_production_conversations(
        project_name=args.project_name,
        output_path=args.output,
        format=args.format,
        days=args.days,
        start_date=args.start_date,
        end_date=args.end_date,
        min_turns=args.min_turns,
        only_successful=args.only_successful,
        compress=args.compress,
        bucket=args.bucket,
        timezone_str=args.timezone,
        limit_hours=args.limit_hours,
    )


if __name__ == "__main__":
    main()
