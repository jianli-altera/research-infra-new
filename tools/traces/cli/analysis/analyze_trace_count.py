#!/usr/bin/env python3
"""
CLI tool for analyzing trace counts in exported LangSmith traces.

This tool uses the core library to count unique traces and provide
statistics on trace distribution.
"""

import argparse
import sys

from traces.core import count_unique_traces, get_gcs_credentials, validate_credentials


def print_results(results: dict, verbose: bool = True) -> None:
    """Print analysis results in a formatted way."""
    if not verbose:
        return

    print()
    print("=" * 80)
    print("RESULTS")
    print("=" * 80)
    print(f"Total rows: {results['total_rows']:,}")
    print(f"Unique trace_ids: {results['unique_trace_ids']:,}")
    print(f"Traces per row ratio: {results['traces_per_row_ratio']:.2%}")

    if results["total_rows"] > 0:
        avg_rows = results["total_rows"] / results["unique_trace_ids"]
        print(f"Average rows per trace: {avg_rows:.1f}")
    print()

    # Show breakdown by hour
    breakdown = results.get("breakdown_by_hour", [])
    if breakdown:
        print(f"Breakdown by hour ({len(breakdown)} hours total):")
        for time_range, traces, rows in breakdown[:20]:
            print(f"  {time_range}: {traces:,} unique traces ({rows:,} rows)")

        if len(breakdown) > 20:
            print(f"  ... and {len(breakdown) - 20} more hours")
        print()


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Analyze trace counts in GCS exported traces using DuckDB",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Analyze longcut-web traces
  %(prog)s --prefix production/longcut-web

  # Analyze longcut traces with explicit credentials
  %(prog)s --prefix production/longcut --access-key KEY --secret-key SECRET

  # Quiet mode (less output)
  %(prog)s --prefix production/longcut-web --quiet

Environment Variables:
  GCS_ACCESS_KEY_ID      GCS HMAC access key
  GCS_SECRET_ACCESS_KEY  GCS HMAC secret key
        """,
    )
    parser.add_argument(
        "--bucket",
        default="langsmith-traces-prod",
        help="GCS bucket name (default: langsmith-traces-prod)",
    )
    parser.add_argument(
        "--prefix",
        default="production/longcut-web",
        help="Path prefix (default: production/longcut-web)",
    )
    parser.add_argument(
        "--access-key",
        help="GCS HMAC access key (or set GCS_ACCESS_KEY_ID env var)",
    )
    parser.add_argument(
        "--secret-key",
        help="GCS HMAC secret key (or set GCS_SECRET_ACCESS_KEY env var)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress progress output",
    )

    args = parser.parse_args()

    # Get credentials
    access_key = args.access_key
    secret_key = args.secret_key

    if not access_key or not secret_key:
        env_access_key, env_secret_key = get_gcs_credentials()
        access_key = access_key or env_access_key
        secret_key = secret_key or env_secret_key

    try:
        access_key, secret_key = validate_credentials(
            access_key, secret_key, "GCS credentials"
        )
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        print(
            "Provide via --access-key/--secret-key or GCS_ACCESS_KEY_ID/GCS_SECRET_ACCESS_KEY env vars",
            file=sys.stderr,
        )
        return 1

    # Print header
    if not args.quiet:
        print("=" * 80)
        print("ANALYZING TRACE COUNTS")
        print("=" * 80)
        print(f"Bucket: gs://{args.bucket}/{args.prefix}")
        print()
        print(f"Reading from: s3://{args.bucket}/{args.prefix}/**/*.parquet")
        print()
        print("Counting total rows...")

    try:
        # Use core library function
        results = count_unique_traces(
            bucket_name=args.bucket,
            prefix=args.prefix,
            access_key=access_key,
            secret_key=secret_key,
        )

        # Print results
        print_results(results, verbose=not args.quiet)

        if not args.quiet:
            print("✓ Analysis complete!")

        return 0

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        if not args.quiet:
            import traceback

            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
