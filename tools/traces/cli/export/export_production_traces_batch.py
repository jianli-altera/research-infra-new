#!/usr/bin/env python3
"""
Batch export script for production LangSmith traces.

This script exports production traces over multiple days with hourly granularity
and concurrent execution for faster processing.

Features:
- Multi-day export support
- Hourly granularity with clear organization
- Concurrent export jobs (configurable)
- Rate limit handling with backoff
- Progress tracking and resume capability

Usage:
    # Export last 7 days with 3 concurrent jobs
    python export_production_traces_batch.py \\
        --project-id e81c848e-2779-4f9d-8235-d554abc1ee57 \\
        --project-name longcut-web \\
        --days 7 \\
        --concurrency 3

    # Export specific date range
    python export_production_traces_batch.py \\
        --project-id e81c848e-2779-4f9d-8235-d554abc1ee57 \\
        --project-name longcut-web \\
        --start-date 2025-11-01 \\
        --end-date 2025-11-30 \\
        --concurrency 5
"""

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pytz

# Import from the single-hour export script
from traces.cli.export.export_production_traces import (
    LangSmithProductionExporter,
    export_production_hour,
)

try:
    from google.cloud import storage

    HAS_GCS_CLIENT = True
except ImportError:
    HAS_GCS_CLIENT = False


class CoverageTracker:
    """Track export coverage to avoid duplicate exports."""

    def __init__(self, project_name: str, coverage_dir: str = ".coverage"):
        """
        Initialize coverage tracker.

        Args:
            project_name: Project name
            coverage_dir: Directory to store coverage metadata
        """
        self.project_name = project_name
        self.coverage_dir = Path(coverage_dir)
        self.coverage_file = self.coverage_dir / f"{project_name}.json"

        # Create coverage directory if it doesn't exist
        self.coverage_dir.mkdir(exist_ok=True)

        # Load existing coverage
        self.coverage = self._load_coverage()

    def _load_coverage(self) -> Dict:
        """Load coverage metadata from file."""
        if self.coverage_file.exists():
            with open(self.coverage_file, "r") as f:
                return json.load(f)
        return {
            "project_name": self.project_name,
            "exported_hours": {},
            "last_updated": None,
        }

    def _save_coverage(self):
        """Save coverage metadata to file."""
        self.coverage["last_updated"] = datetime.now(timezone.utc).isoformat()
        with open(self.coverage_file, "w") as f:
            json.dump(self.coverage, f, indent=2)

    def is_hour_exported(self, start_time: datetime) -> Optional[Dict]:
        """
        Check if an hour has already been exported.

        Args:
            start_time: Hour start time

        Returns:
            Export metadata if exists, None otherwise
        """
        hour_key = start_time.isoformat()
        return self.coverage["exported_hours"].get(hour_key)

    def mark_hour_exported(
        self, start_time: datetime, end_time: datetime, export_result: Dict
    ):
        """
        Mark an hour as exported.

        Args:
            start_time: Hour start time
            end_time: Hour end time
            export_result: Export result dictionary
        """
        hour_key = start_time.isoformat()
        self.coverage["exported_hours"][hour_key] = {
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "export_id": export_result.get("export_id"),
            "status": export_result.get("status"),
            "time_range": export_result.get("time_range"),
            "gcs_path": export_result.get("gcs_path"),
            "exported_at": datetime.now(timezone.utc).isoformat(),
        }
        self._save_coverage()

    def get_coverage_stats(self) -> Dict:
        """Get coverage statistics."""
        total = len(self.coverage["exported_hours"])
        completed = sum(
            1
            for h in self.coverage["exported_hours"].values()
            if h.get("status") == "completed"
        )
        skipped = sum(
            1
            for h in self.coverage["exported_hours"].values()
            if h.get("status") == "skipped"
        )

        return {
            "total_hours_tracked": total,
            "completed": completed,
            "skipped": skipped,
        }


def check_gcs_export_exists(bucket_name: str, prefix: str) -> bool:
    """
    Check if export already exists in GCS.

    Args:
        bucket_name: GCS bucket name
        prefix: Path prefix to check

    Returns:
        True if files exist in the prefix, False otherwise
    """
    if not HAS_GCS_CLIENT:
        # Can't check GCS without client library
        return False

    try:
        # Use anonymous client or authenticated client
        # For this use case, we'll check via listing (doesn't need auth to check existence)
        import subprocess

        result = subprocess.run(
            ["gsutil", "ls", f"gs://{bucket_name}/{prefix}/"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.returncode == 0 and len(result.stdout.strip()) > 0
    except Exception:
        # If check fails, assume doesn't exist (will attempt export)
        return False


def verify_export_status(export_id: str, api_key: str, tenant_id: str) -> str:
    """
    Verify the status of an export job.

    Args:
        export_id: Export ID to check
        api_key: LangSmith API key
        tenant_id: Tenant ID

    Returns:
        Export status string ("Completed", "Running", etc.)
    """
    import requests

    headers = {
        "X-API-Key": api_key,
        "X-Tenant-Id": tenant_id,
    }

    try:
        url = f"https://api.smith.langchain.com/api/v1/bulk-exports/{export_id}"
        response = requests.get(url, headers=headers)
        response.raise_for_status()

        export_data = response.json()
        return export_data.get("status", "Unknown")
    except Exception as e:
        return f"Error: {e}"


def generate_hourly_ranges(
    start_date: datetime,
    end_date: datetime,
    timezone_str: str = "America/Los_Angeles",
) -> List[Tuple[datetime, datetime]]:
    """
    Generate hourly time ranges between start and end dates.

    Args:
        start_date: Start date (inclusive)
        end_date: End date (exclusive)
        timezone_str: Timezone for date interpretation

    Returns:
        List of (start_time, end_time) tuples in UTC
    """
    tz = pytz.timezone(timezone_str)

    # Normalize to start of day in local timezone
    start_local = tz.localize(
        datetime(start_date.year, start_date.month, start_date.day, 0, 0, 0)
    )
    end_local = tz.localize(
        datetime(end_date.year, end_date.month, end_date.day, 0, 0, 0)
    )

    ranges = []
    current = start_local

    while current < end_local:
        hour_start = current
        hour_end = current + timedelta(hours=1)

        # Convert to UTC
        hour_start_utc = hour_start.astimezone(timezone.utc)
        hour_end_utc = hour_end.astimezone(timezone.utc)

        ranges.append((hour_start_utc, hour_end_utc))
        current = hour_end

    return ranges


def export_hour_with_retry(
    project_id: str,
    project_name: str,
    start_time: datetime,
    end_time: datetime,
    bucket_name: str,
    max_retries: int = 3,
    quiet: bool = True,
) -> Dict:
    """
    Export one hour with retry logic for rate limiting.

    Args:
        project_id: LangSmith project ID
        project_name: Project name
        start_time: Start time (UTC)
        end_time: End time (UTC)
        bucket_name: GCS bucket name
        max_retries: Maximum retry attempts
        quiet: Suppress verbose output during export

    Returns:
        Export result dictionary
    """
    import io
    import sys

    for attempt in range(max_retries):
        try:
            # Suppress stdout if quiet mode
            if quiet:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()

            try:
                result = export_production_hour(
                    project_id=project_id,
                    project_name=project_name,
                    start_time=start_time,
                    end_time=end_time,
                    bucket_name=bucket_name,
                    wait_for_completion=True,
                )
            finally:
                if quiet:
                    sys.stdout = old_stdout

            return result

        except Exception as e:
            error_msg = str(e)

            # Handle rate limiting
            if "429" in error_msg or "Too Many Requests" in error_msg:
                if attempt < max_retries - 1:
                    wait_time = (attempt + 1) * 60  # 1min, 2min, 3min
                    print(f"   Rate limited. Waiting {wait_time}s before retry...")
                    time.sleep(wait_time)
                    continue
                else:
                    return {
                        "status": "failed",
                        "error": "rate_limited",
                        "message": error_msg,
                        "start_time": start_time.isoformat(),
                        "end_time": end_time.isoformat(),
                    }

            # Handle other errors
            return {
                "status": "failed",
                "error": "export_failed",
                "message": error_msg,
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
            }

    return {
        "status": "failed",
        "error": "max_retries_exceeded",
        "start_time": start_time.isoformat(),
        "end_time": end_time.isoformat(),
    }


def batch_export_production_traces(
    project_id: str,
    project_name: str,
    start_date: datetime,
    end_date: datetime,
    bucket_name: str = "shortcut-training-data",
    concurrency: int = 3,
    timezone_str: str = "America/Los_Angeles",
    api_key: Optional[str] = None,
    tenant_id: str = "41811a76-9a59-4ac5-8510-83250ff90014",
) -> Dict:
    """
    Batch export production traces over multiple days with hourly granularity.

    Args:
        project_id: LangSmith project ID
        project_name: Project name
        start_date: Start date (inclusive)
        end_date: End date (exclusive)
        bucket_name: GCS bucket name
        concurrency: Number of concurrent export jobs
        timezone_str: Timezone for date interpretation
        api_key: LangSmith API key (for status verification)
        tenant_id: Tenant ID (for status verification)

    Returns:
        Summary dictionary with results
    """
    print("=" * 80)
    print("BATCH PRODUCTION TRACE EXPORT")
    print("=" * 80)
    print(f"Project: {project_name} (ID: {project_id})")
    print(f"Date range: {start_date.date()} to {end_date.date()} ({timezone_str})")
    print(f"Concurrency: {concurrency} concurrent exports")
    print(f"GCS Bucket: gs://{bucket_name}/langsmith-traces/production/{project_name}/")
    print()

    # Initialize coverage tracker
    tracker = CoverageTracker(project_name)
    stats = tracker.get_coverage_stats()
    print(f"Coverage tracker loaded: {stats['completed']} hours already exported")
    print()

    # Generate hourly ranges
    print("Generating hourly export tasks...")
    hourly_ranges = generate_hourly_ranges(start_date, end_date, timezone_str)
    total_hours = len(hourly_ranges)

    print(f"   Total hours to export: {total_hours}")
    print(f"   Estimated time (sequential): {total_hours * 3.5:.0f} minutes")
    print(
        f"   Estimated time (concurrent={concurrency}): {(total_hours * 3.5) / concurrency:.0f} minutes"
    )
    print()

    # Track results
    results = {
        "completed": [],
        "skipped": [],
        "failed": [],
        "already_exported": [],
    }

    start_batch = time.time()

    # Filter out already-exported hours
    hours_to_export = []
    for start_time, end_time in hourly_ranges:
        # Check coverage tracker
        existing = tracker.is_hour_exported(start_time)

        if existing:
            # Verify export status
            export_id = existing.get("export_id")
            if export_id and api_key:
                status = verify_export_status(export_id, api_key, tenant_id)

                if status == "Completed":
                    # Already exported and verified
                    results["already_exported"].append(
                        {
                            "start_time": start_time.isoformat(),
                            "end_time": end_time.isoformat(),
                            "export_id": export_id,
                            "gcs_path": existing.get("gcs_path"),
                        }
                    )
                    start_pst = start_time.astimezone(
                        pytz.timezone("America/Los_Angeles")
                    )
                    time_range = f"{start_pst.strftime('%Y-%m-%d_%H')}-{(start_pst + timedelta(hours=1)).strftime('%H')}"
                    print(
                        f"⊙ Already exported (verified): {time_range} (export_id: {export_id[:8]}...)"
                    )
                    continue
                elif status.startswith("Error"):
                    # Can't verify, will re-export
                    print(
                        f"⚠ Could not verify export {export_id[:8]}..., will re-export"
                    )
            else:
                # No export_id or can't verify, skip if status was completed
                if existing.get("status") == "completed":
                    results["already_exported"].append(
                        {
                            "start_time": start_time.isoformat(),
                            "end_time": end_time.isoformat(),
                            "gcs_path": existing.get("gcs_path"),
                        }
                    )
                    start_pst = start_time.astimezone(
                        pytz.timezone("America/Los_Angeles")
                    )
                    time_range = f"{start_pst.strftime('%Y-%m-%d_%H')}-{(start_pst + timedelta(hours=1)).strftime('%H')}"
                    print(f"⊙ Already exported: {time_range}")
                    continue

        hours_to_export.append((start_time, end_time))

    print()
    print(f"Hours to export: {len(hours_to_export)}")
    print(f"Already exported (skipping): {len(results['already_exported'])}")
    print()

    if len(hours_to_export) == 0:
        print("All hours already exported! Nothing to do.")
        return results

    # Execute exports concurrently
    print(f"Starting concurrent exports (max {concurrency} at a time)...")
    print()

    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        # Submit all tasks
        future_to_range = {}
        for start_time, end_time in hours_to_export:
            future = executor.submit(
                export_hour_with_retry,
                project_id,
                project_name,
                start_time,
                end_time,
                bucket_name,
            )
            future_to_range[future] = (start_time, end_time)

        # Submit message
        print(f"Submitted {len(hours_to_export)} tasks to {concurrency} workers")
        print()

        # Process completed tasks
        completed_count = 0
        for future in as_completed(future_to_range):
            completed_count += 1
            start_time, end_time = future_to_range[future]

            try:
                result = future.result()

                # Categorize result
                status = result.get("status")
                timestamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
                if status == "completed":
                    results["completed"].append(result)
                    # Save to coverage tracker
                    tracker.mark_hour_exported(start_time, end_time, result)
                    print(
                        f"[{timestamp}] ✓ [{completed_count}/{len(hours_to_export)}] Completed: {result['time_range']}"
                    )
                elif status == "skipped":
                    results["skipped"].append(result)
                    # Save skipped to coverage tracker too
                    tracker.mark_hour_exported(start_time, end_time, result)
                    print(
                        f"[{timestamp}] ⊘ [{completed_count}/{len(hours_to_export)}] Skipped (no data): {result.get('time_range', start_time.isoformat())}"
                    )
                else:
                    results["failed"].append(result)
                    print(
                        f"[{timestamp}] ✗ [{completed_count}/{len(hours_to_export)}] Failed: {start_time.isoformat()} - {result.get('error', 'unknown')}"
                    )

            except Exception as e:
                results["failed"].append(
                    {
                        "status": "failed",
                        "error": "exception",
                        "message": str(e),
                        "start_time": start_time.isoformat(),
                        "end_time": end_time.isoformat(),
                    }
                )
                print(
                    f"✗ [{completed_count}/{len(hours_to_export)}] Exception: {start_time.isoformat()} - {e}"
                )

    elapsed = time.time() - start_batch

    # Print summary
    print()
    print("=" * 80)
    print("BATCH EXPORT SUMMARY")
    print("=" * 80)
    print(f"Total hours: {total_hours}")
    print(f"Already exported (skipped): {len(results['already_exported'])}")
    print(f"Newly completed: {len(results['completed'])}")
    print(f"Skipped (no data): {len(results['skipped'])}")
    print(f"Failed: {len(results['failed'])}")
    print(f"Total time: {elapsed / 60:.1f} minutes")
    if len(hours_to_export) > 0:
        print(f"Average time per hour: {elapsed / len(hours_to_export):.1f} seconds")
    print()

    if results["failed"]:
        print("Failed exports:")
        for failed in results["failed"]:
            print(
                f"  - {failed.get('start_time', 'unknown')}: {failed.get('error', 'unknown')}"
            )
        print()

    # Save detailed results
    results_file = (
        f"export_results_{project_name}_{start_date.date()}_{end_date.date()}.json"
    )
    with open(results_file, "w") as f:
        json.dump(results, f, indent=2)
    print(f"Detailed results saved to: {results_file}")
    print()

    return results


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Batch export production LangSmith traces (multi-day, hourly)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Export last 7 days with 3 concurrent jobs
  %(prog)s \\
    --project-id e81c848e-2779-4f9d-8235-d554abc1ee57 \\
    --project-name longcut-web \\
    --days 7 \\
    --concurrency 3

  # Export specific date range with 5 concurrent jobs
  %(prog)s \\
    --project-id e81c848e-2779-4f9d-8235-d554abc1ee57 \\
    --project-name longcut-web \\
    --start-date 2025-11-01 \\
    --end-date 2025-11-30 \\
    --concurrency 5

  # Export last 30 days (backfill)
  %(prog)s \\
    --project-id e81c848e-2779-4f9d-8235-d554abc1ee57 \\
    --project-name longcut-web \\
    --days 30 \\
    --concurrency 3

Environment variables:
  LANGSMITH_API_KEY      Required: LangSmith API key
  GCS_ACCESS_KEY_ID      Required: GCS HMAC Access ID
  GCS_SECRET_ACCESS_KEY  Required: GCS HMAC Secret
        """,
    )

    parser.add_argument(
        "--project-id",
        required=True,
        help="LangSmith project ID (session_id)",
    )
    parser.add_argument(
        "--project-name",
        required=True,
        help="Project name (e.g., longcut-web, longcut)",
    )

    # Date range options
    date_group = parser.add_mutually_exclusive_group(required=True)
    date_group.add_argument(
        "--days",
        type=int,
        help="Number of days to export (counting back from today)",
    )
    date_group.add_argument(
        "--start-date",
        help="Start date in YYYY-MM-DD format (use with --end-date)",
    )

    parser.add_argument(
        "--end-date",
        help="End date in YYYY-MM-DD format (exclusive, use with --start-date)",
    )
    parser.add_argument(
        "--timezone",
        default="America/Los_Angeles",
        help="Timezone for date interpretation (default: America/Los_Angeles)",
    )
    parser.add_argument(
        "--bucket",
        default="shortcut-training-data",
        help="GCS bucket name (default: shortcut-training-data)",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=3,
        help="Number of concurrent export jobs (default: 3, recommended: 3-5)",
    )

    args = parser.parse_args()

    # Validate environment variables
    if not os.getenv("LANGSMITH_API_KEY"):
        print("Error: LANGSMITH_API_KEY environment variable not set")
        return 1

    if not os.getenv("GCS_ACCESS_KEY_ID") or not os.getenv("GCS_SECRET_ACCESS_KEY"):
        print("Error: GCS_ACCESS_KEY_ID and GCS_SECRET_ACCESS_KEY must be set")
        return 1

    # Parse date range
    try:
        tz = pytz.timezone(args.timezone)

        if args.days:
            # Calculate date range from days
            now = datetime.now(tz)
            end_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
            start_date = end_date - timedelta(days=args.days)
        else:
            # Parse explicit dates
            if not args.end_date:
                print("Error: --end-date is required when using --start-date")
                return 1

            start_parts = args.start_date.split("-")
            start_date = datetime(
                int(start_parts[0]), int(start_parts[1]), int(start_parts[2])
            )

            end_parts = args.end_date.split("-")
            end_date = datetime(int(end_parts[0]), int(end_parts[1]), int(end_parts[2]))

    except Exception as e:
        print(f"Error parsing dates: {e}")
        return 1

    # Validate concurrency
    if args.concurrency < 1:
        print("Error: --concurrency must be at least 1")
        return 1
    if args.concurrency > 10:
        print("Warning: Concurrency > 10 may hit rate limits. Recommended: 3-5")
        print("Proceeding anyway...")
        print()

    # Run batch export
    try:
        api_key = os.getenv("LANGSMITH_API_KEY")

        results = batch_export_production_traces(
            project_id=args.project_id,
            project_name=args.project_name,
            start_date=start_date,
            end_date=end_date,
            bucket_name=args.bucket,
            concurrency=args.concurrency,
            timezone_str=args.timezone,
            api_key=api_key,
        )

        # Return exit code based on results
        if results["failed"]:
            return 1
        return 0

    except Exception as e:
        print(f"\nError: {e}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
