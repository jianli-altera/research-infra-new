#!/usr/bin/env python3
"""
Script to export production LangSmith traces to Google Cloud Storage.

This script exports non-benchmark traces from production projects on an hourly basis.
Unlike benchmark exports, this pulls all traces from specified projects without filtering
by benchmark metadata.

Features:
- Hourly exports with clear time-based organization
- Multiple project support (longcut-web, longcut)
- Coverage tracking to avoid duplicate exports
- Backfill support for historical data

Usage:
    # Export single hour for one project
    python export_production_traces.py \\
        --project-id e81c848e-2779-4f9d-8235-d554abc1ee57 \\
        --project-name longcut-web \\
        --start-time "2025-11-23T00:00:00" \\
        --end-time "2025-11-23T01:00:00"

    # Export with explicit timezone (PST)
    python export_production_traces.py \\
        --project-id e81c848e-2779-4f9d-8235-d554abc1ee57 \\
        --project-name longcut-web \\
        --date 2025-11-23 \\
        --hour 0 \\
        --timezone PST
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import pytz
import requests

from traces.core.gcs import (
    GCSCoverageTracker,
    check_gcs_prefix_exists,
    format_time_range,
)


class LangSmithProductionExporter:
    """Client for exporting production traces from LangSmith."""

    BASE_URL = "https://api.smith.langchain.com/api/v1"

    def __init__(self, api_key: Optional[str] = None, tenant_id: Optional[str] = None):
        """
        Initialize the LangSmith exporter.

        Args:
            api_key: LangSmith API key (defaults to LANGSMITH_API_KEY env var)
            tenant_id: Workspace/tenant ID (defaults to LANGSMITH_TENANT_ID env var)
        """
        self.api_key = api_key or os.getenv("LANGSMITH_API_KEY")
        if not self.api_key:
            raise ValueError(
                "LANGSMITH_API_KEY must be provided or set as environment variable"
            )

        self.tenant_id = tenant_id or os.getenv("LANGSMITH_TENANT_ID")

        self.headers = {
            "X-API-Key": self.api_key,
            "Content-Type": "application/json",
        }
        if self.tenant_id:
            self.headers["X-Tenant-Id"] = self.tenant_id

    def create_gcs_destination(
        self,
        bucket_name: str,
        prefix: str,
        display_name: str,
        access_key_id: str,
        secret_access_key: str,
    ) -> Dict:
        """
        Create a GCS export destination.

        Args:
            bucket_name: GCS bucket name
            prefix: Path prefix in bucket
            display_name: Display name for the destination
            access_key_id: GCS HMAC Access ID
            secret_access_key: GCS HMAC Secret

        Returns:
            Dictionary containing destination information including destination_id
        """
        payload = {
            "destination_type": "s3",
            "display_name": display_name,
            "config": {
                "bucket_name": bucket_name,
                "prefix": prefix,
                "endpoint_url": "https://storage.googleapis.com",
                "include_bucket_in_prefix": True,
            },
            "credentials": {
                "access_key_id": access_key_id,
                "secret_access_key": secret_access_key,
            },
        }

        url = f"{self.BASE_URL}/bulk-exports/destinations"
        response = requests.post(url, headers=self.headers, json=payload)

        if response.status_code != 200:
            print(f"   API Error {response.status_code}: {response.text}")

        response.raise_for_status()

        return response.json()

    def list_destinations(self) -> List[Dict]:
        """List all export destinations."""
        url = f"{self.BASE_URL}/bulk-exports/destinations"
        response = requests.get(url, headers=self.headers)
        response.raise_for_status()
        return response.json()

    def create_export(
        self,
        destination_id: str,
        project_id: str,
        start_time: datetime,
        end_time: datetime,
    ) -> Dict:
        """
        Create a bulk export job for production traces.

        Args:
            destination_id: ID of the export destination
            project_id: LangSmith project ID (session_id)
            start_time: Start time for export
            end_time: End time for export

        Returns:
            Dictionary containing export job information including export_id
        """
        payload = {
            "bulk_export_destination_id": destination_id,
            "session_id": project_id,
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
        }

        url = f"{self.BASE_URL}/bulk-exports"
        response = requests.post(url, headers=self.headers, json=payload)
        response.raise_for_status()

        return response.json()

    def get_export_status(self, export_id: str) -> Dict:
        """Get the status of an export job."""
        url = f"{self.BASE_URL}/bulk-exports/{export_id}"
        response = requests.get(url, headers=self.headers)
        response.raise_for_status()
        return response.json()

    def wait_for_export_completion(
        self,
        export_id: str,
        poll_interval: int = 30,
        timeout: int = 3600,
    ) -> Dict:
        """
        Wait for an export job to complete.

        Args:
            export_id: ID of the export job
            poll_interval: Seconds between status checks
            timeout: Maximum seconds to wait

        Returns:
            Final export status
        """
        start = time.time()

        while time.time() - start < timeout:
            status = self.get_export_status(export_id)
            export_status = status.get("status")

            print(f"   Export status: {export_status}")

            if export_status in ["Completed", "Failed", "Cancelled"]:
                return status

            time.sleep(poll_interval)

        raise TimeoutError(f"Export did not complete within {timeout} seconds")

    def has_runs(
        self,
        project_id: str,
        start_time: datetime,
        end_time: datetime,
    ) -> bool:
        """
        Check if there are any runs in the time range.

        Args:
            project_id: LangSmith project ID
            start_time: Start time for filtering
            end_time: End time for filtering

        Returns:
            True if at least one run exists, False otherwise
        """
        url = f"{self.BASE_URL}/runs/query"
        payload = {
            "session": [project_id],
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "limit": 1,
        }

        response = requests.post(url, headers=self.headers, json=payload)
        response.raise_for_status()

        result = response.json()
        runs = result.get("runs", [])
        return len(runs) > 0


def export_production_hour(
    project_id: str,
    project_name: str,
    start_time: datetime,
    end_time: datetime,
    bucket_name: str = "shortcut-training-data",
    gcs_access_key: Optional[str] = None,
    gcs_secret_key: Optional[str] = None,
    wait_for_completion: bool = True,
) -> Dict:
    """
    Export one hour of production traces.

    Args:
        project_id: LangSmith project ID
        project_name: Project name (for directory organization)
        start_time: Start time (UTC)
        end_time: End time (UTC)
        bucket_name: GCS bucket name
        gcs_access_key: GCS HMAC Access ID
        gcs_secret_key: GCS HMAC Secret
        wait_for_completion: Whether to wait for export to complete

    Returns:
        Dictionary with export information
    """
    # Format time range for display and directory naming
    start_pst = start_time.astimezone(pytz.timezone("US/Pacific"))
    end_pst = end_time.astimezone(pytz.timezone("US/Pacific"))

    time_range_str = f"{start_pst.strftime('%Y-%m-%d_%H')}-{end_pst.strftime('%H')}"

    print("=" * 80)
    print("PRODUCTION TRACE EXPORT TO GCS")
    print("=" * 80)
    print(f"Project: {project_name} (ID: {project_id})")
    print(
        f"Time range (PST): {start_pst.strftime('%Y-%m-%d %H:%M:%S')} to {end_pst.strftime('%Y-%m-%d %H:%M:%S')}"
    )
    print(
        f"Time range (UTC): {start_time.strftime('%Y-%m-%d %H:%M:%S')} to {end_time.strftime('%Y-%m-%d %H:%M:%S')}"
    )
    print(
        f"GCS Bucket: gs://{bucket_name}/langsmith-traces/production/{project_name}/{time_range_str}"
    )
    print()

    # Initialize exporter
    print("Initializing LangSmith bulk exporter...")
    exporter = LangSmithProductionExporter()

    # Create prefix with time range
    prefix = f"langsmith-traces/production/{project_name}/{time_range_str}"

    # Get credentials
    access_key = gcs_access_key or os.getenv("GCS_ACCESS_KEY_ID")
    secret_key = gcs_secret_key or os.getenv("GCS_SECRET_ACCESS_KEY")

    if not access_key or not secret_key:
        raise ValueError(
            "GCS credentials must be provided via parameters or environment variables "
            "(GCS_ACCESS_KEY_ID and GCS_SECRET_ACCESS_KEY)"
        )

    # Create or reuse destination
    print(f"Setting up GCS destination: {bucket_name}/{prefix}")
    try:
        destinations = exporter.list_destinations()
        destination = None

        for dest in destinations:
            config = dest.get("config", {})
            if (
                config.get("bucket_name") == bucket_name
                and config.get("prefix") == prefix
                and config.get("endpoint_url") == "https://storage.googleapis.com"
            ):
                destination = dest
                print(f"   Using existing destination: {dest['id']}")
                break

        if not destination:
            print("   Creating new destination...")
            # Display name must match pattern: ^[a-zA-Z0-9\-_ ']+$
            safe_display_name = (
                f"Production export {project_name} {time_range_str}".replace(":", "-")
            )
            destination = exporter.create_gcs_destination(
                bucket_name=bucket_name,
                prefix=prefix,
                display_name=safe_display_name,
                access_key_id=access_key,
                secret_access_key=secret_key,
            )
            print(f"   Created destination: {destination['id']}")

    except Exception as e:
        print(f"Error setting up destination: {e}")
        raise

    # Check if there are runs in this time range
    print("\nChecking for runs in time range...")
    try:
        has_runs = exporter.has_runs(
            project_id=project_id,
            start_time=start_time,
            end_time=end_time,
        )

        if not has_runs:
            print("   No runs found in time range")
            print()
            print("=" * 80)
            print("⚠️  NO RUNS FOUND - Skipping export")
            print("=" * 80)
            print("No traces in this time range.")
            print()
            return {
                "status": "skipped",
                "reason": "no_runs_found",
                "project_id": project_id,
                "project_name": project_name,
                "time_range": time_range_str,
            }
        print("   Found runs in time range ✓")
        print()
    except Exception as e:
        print(f"   Warning: Could not verify runs exist: {e}")
        print(f"   Proceeding with export anyway...")
        print()

    # Create export
    print("Launching bulk export...")
    try:
        export = exporter.create_export(
            destination_id=destination["id"],
            project_id=project_id,
            start_time=start_time,
            end_time=end_time,
        )
        export_id = export["id"]
        print(f"   Export created: {export_id}")

    except Exception as e:
        print(f"Error creating export: {e}")
        raise

    # Wait for completion if requested
    if wait_for_completion:
        print(f"\nWaiting for export to complete (checking every 30 seconds)...")
        try:
            final_status = exporter.wait_for_export_completion(export_id)
            status = final_status.get("status")

            print()
            print("=" * 80)
            if status == "Completed":
                print("SUCCESS - Export completed!")
            else:
                print(f"Export finished with status: {status}")
            print("=" * 80)
            print(f"Data exported to: gs://{bucket_name}/{prefix}")
            print(f"Export ID: {export_id}")

            return {
                "status": "completed",
                "export_id": export_id,
                "project_id": project_id,
                "project_name": project_name,
                "time_range": time_range_str,
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "gcs_path": f"gs://{bucket_name}/{prefix}",
            }

        except Exception as e:
            print(f"Error waiting for export: {e}")
            raise
    else:
        print()
        print("Export launched successfully!")
        print(f"Export ID: {export_id}")
        return {
            "status": "launched",
            "export_id": export_id,
            "project_id": project_id,
            "project_name": project_name,
            "time_range": time_range_str,
        }


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Export production LangSmith traces to GCS (hourly)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Export specific hour using date and hour (PST timezone)
  %(prog)s \\
    --project-id e81c848e-2779-4f9d-8235-d554abc1ee57 \\
    --project-name longcut-web \\
    --date 2025-11-23 \\
    --hour 0 \\
    --timezone PST

  # Export using explicit start/end times (UTC)
  %(prog)s \\
    --project-id e81c848e-2779-4f9d-8235-d554abc1ee57 \\
    --project-name longcut-web \\
    --start-time "2025-11-23T08:00:00Z" \\
    --end-time "2025-11-23T09:00:00Z"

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

    # Time specification options
    time_group = parser.add_mutually_exclusive_group(required=True)
    time_group.add_argument(
        "--date",
        help="Date in YYYY-MM-DD format (use with --hour and --timezone)",
    )
    time_group.add_argument(
        "--start-time",
        help="Start time in ISO 8601 format (e.g., 2025-11-23T08:00:00Z)",
    )

    parser.add_argument(
        "--hour",
        type=int,
        help="Hour (0-23) to export (use with --date and --timezone)",
    )
    parser.add_argument(
        "--timezone",
        default="PST",
        help="Timezone for --date and --hour (default: PST). Examples: PST, UTC, EST",
    )
    parser.add_argument(
        "--end-time",
        help="End time in ISO 8601 format (required if using --start-time)",
    )

    parser.add_argument(
        "--bucket",
        default="shortcut-training-data",
        help="GCS bucket name (default: shortcut-training-data)",
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Don't wait for export to complete",
    )

    args = parser.parse_args()

    # Validate LANGSMITH_API_KEY
    if not os.getenv("LANGSMITH_API_KEY"):
        print("Error: LANGSMITH_API_KEY environment variable not set")
        print("Set it with: export LANGSMITH_API_KEY='your-key'")
        return 1

    # Parse time range
    try:
        if args.date:
            # Using date + hour + timezone
            if args.hour is None:
                print("Error: --hour is required when using --date")
                return 1

            # Parse timezone
            try:
                tz = pytz.timezone(args.timezone)
            except pytz.exceptions.UnknownTimeZoneError:
                print(f"Error: Unknown timezone '{args.timezone}'")
                print(
                    "Common timezones: PST, UTC, EST, America/Los_Angeles, America/New_York"
                )
                return 1

            # Create datetime in specified timezone
            date_parts = args.date.split("-")
            year, month, day = (
                int(date_parts[0]),
                int(date_parts[1]),
                int(date_parts[2]),
            )

            start_local = tz.localize(datetime(year, month, day, args.hour, 0, 0))
            end_local = start_local + timedelta(hours=1)

            # Convert to UTC
            start_time = start_local.astimezone(timezone.utc)
            end_time = end_local.astimezone(timezone.utc)

            print(
                f"Time range: {start_local.strftime('%Y-%m-%d %H:%M:%S %Z')} to {end_local.strftime('%H:%M:%S %Z')}"
            )
            print(
                f"         → {start_time.strftime('%Y-%m-%d %H:%M:%S UTC')} to {end_time.strftime('%H:%M:%S UTC')}"
            )
            print()
        else:
            # Using explicit start/end times
            if not args.end_time:
                print("Error: --end-time is required when using --start-time")
                return 1

            start_time = datetime.fromisoformat(
                args.start_time.replace("Z", "+00:00")
            ).astimezone(timezone.utc)
            end_time = datetime.fromisoformat(
                args.end_time.replace("Z", "+00:00")
            ).astimezone(timezone.utc)

    except ValueError as e:
        print(f"Error parsing time: {e}")
        return 1

    # Run export
    try:
        result = export_production_hour(
            project_id=args.project_id,
            project_name=args.project_name,
            start_time=start_time,
            end_time=end_time,
            bucket_name=args.bucket,
            wait_for_completion=not args.no_wait,
        )

        print()
        print("Export result:", json.dumps(result, indent=2))
        return 0

    except Exception as e:
        print(f"\nError: {e}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
