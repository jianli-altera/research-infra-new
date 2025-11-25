#!/usr/bin/env python3
"""
Export benchmark traces to S3/GCS using LangSmith's Bulk Export API.

This script uses the LangSmith Bulk Export API to export benchmark trace data
in Parquet format to S3 or GCS for offline analysis and archival.

Features:
- Create S3 export destinations
- Launch one-time or scheduled bulk exports
- Monitor export job status
- Support for filtering by time range and custom filters
- Configurable field selection to reduce export size

Usage:
    # Export a specific benchmark's traces
    python export_benchmark_traces.py \\
        --benchmark-id benchmark_20251112_071952_6a1abc9b \\
        --start-time 2025-11-12T07:00:00Z \\
        --end-time 2025-11-12T10:00:00Z

    # Create a scheduled export (runs every 24 hours)
    python export_benchmark_traces.py \\
        --project-name longcut-staging \\
        --start-time 2025-11-12T00:00:00Z \\
        --scheduled \\
        --interval-hours 24

Requirements:
    - LANGSMITH_API_KEY environment variable
    - AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY for S3 access
    - S3 bucket with proper permissions
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional

import requests


class LangSmithBulkExporter:
    """Client for LangSmith Bulk Export API."""

    BASE_URL = "https://api.smith.langchain.com/api/v1"

    def __init__(
        self,
        api_key: Optional[str] = None,
        tenant_id: Optional[str] = None,
    ):
        """
        Initialize the bulk exporter.

        Args:
            api_key: LangSmith API key (defaults to LANGSMITH_API_KEY env var)
            tenant_id: LangSmith workspace/tenant ID (defaults to LANGSMITH_TENANT_ID env var)
        """
        self.api_key = api_key or os.getenv("LANGSMITH_API_KEY")
        self.tenant_id = tenant_id or os.getenv("LANGSMITH_TENANT_ID")

        if not self.api_key:
            raise ValueError(
                "LANGSMITH_API_KEY must be set via parameter or environment variable"
            )

        # Tenant ID is optional - if not provided, API will use the default workspace
        self.headers = {
            "X-API-Key": self.api_key,
            "Content-Type": "application/json",
        }
        if self.tenant_id:
            self.headers["X-Tenant-Id"] = self.tenant_id

    def create_s3_destination(
        self,
        bucket_name: str,
        region: Optional[str] = None,
        prefix: str = "langsmith_exports",
        display_name: str = "S3 Export Destination",
        access_key_id: Optional[str] = None,
        secret_access_key: Optional[str] = None,
        session_token: Optional[str] = None,
        endpoint_url: Optional[str] = None,
    ) -> Dict:
        """
        Create an S3 or GCS export destination.

        Args:
            bucket_name: S3/GCS bucket name
            region: AWS region (e.g., 'us-west-1'). Required for S3, omit for GCS.
            prefix: Key prefix for exports
            display_name: Display name for the destination
            access_key_id: AWS access key or GCS HMAC Access ID
            secret_access_key: AWS secret key or GCS HMAC Secret
            session_token: AWS session token (for SSO, not used for GCS)
            endpoint_url: Endpoint URL (e.g., 'https://storage.googleapis.com' for GCS)

        Returns:
            Dictionary containing destination information including destination_id
        """
        access_key = (
            access_key_id
            or os.getenv("AWS_ACCESS_KEY_ID")
            or os.getenv("GCS_ACCESS_KEY_ID")
        )
        secret_key = (
            secret_access_key
            or os.getenv("AWS_SECRET_ACCESS_KEY")
            or os.getenv("GCS_SECRET_ACCESS_KEY")
        )
        session_token = session_token or os.getenv("AWS_SESSION_TOKEN")

        # Try to get credentials from boto3 if not provided and no endpoint (AWS only)
        if not access_key or not secret_key:
            if not endpoint_url:
                try:
                    import boto3

                    session = boto3.Session()
                    credentials = session.get_credentials()
                    if credentials:
                        access_key = access_key or credentials.access_key
                        secret_key = secret_key or credentials.secret_key
                        session_token = session_token or credentials.token
                except ImportError:
                    pass

        if not access_key or not secret_key:
            raise ValueError(
                "Credentials must be provided via parameters or environment variables"
            )

        credentials_payload = {
            "access_key_id": access_key,
            "secret_access_key": secret_key,
        }

        # Add session token if provided (required for temporary/SSO credentials, AWS only)
        if session_token:
            credentials_payload["session_token"] = session_token

        config = {
            "bucket_name": bucket_name,
            "prefix": prefix,
        }

        # Add region for S3, omit for GCS
        if region:
            config["region"] = region

        # Add endpoint_url for GCS
        if endpoint_url:
            config["endpoint_url"] = endpoint_url

        payload = {
            "destination_type": "s3",
            "display_name": display_name,
            "config": config,
            "credentials": credentials_payload,
        }

        url = f"{self.BASE_URL}/bulk-exports/destinations"
        response = requests.post(url, headers=self.headers, json=payload)
        response.raise_for_status()

        return response.json()

    def list_destinations(self) -> List[Dict]:
        """
        List all export destinations.

        Returns:
            List of destination dictionaries
        """
        url = f"{self.BASE_URL}/bulk-exports/destinations"
        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        return response.json()

    def create_export(
        self,
        destination_id: str,
        project_name: str,
        start_time: datetime,
        end_time: Optional[datetime] = None,
        interval_hours: Optional[int] = None,
        filter_query: Optional[str] = None,
        export_fields: Optional[List[str]] = None,
    ) -> Dict:
        """
        Create a bulk export job.

        Args:
            destination_id: ID of the export destination
            project_name: LangSmith project name to export from
            start_time: Start time for export
            end_time: End time for export (for one-time exports)
            interval_hours: Interval for scheduled exports (1-168 hours)
            filter_query: Optional filter expression (e.g., 'eq(status, "error")')
            export_fields: Optional list of fields to export (reduces size)

        Returns:
            Dictionary containing export job information including export_id

        Note:
            Either end_time (one-time) or interval_hours (scheduled) must be provided.
        """
        if end_time is None and interval_hours is None:
            raise ValueError("Either end_time or interval_hours must be provided")

        if end_time is not None and interval_hours is not None:
            raise ValueError("Cannot specify both end_time and interval_hours")

        # Get the session_id (project ID) from the project name
        session_id = self._get_project_id(project_name)

        payload = {
            "bulk_export_destination_id": destination_id,
            "session_id": session_id,
            "start_time": start_time.isoformat(),
        }

        if end_time:
            payload["end_time"] = end_time.isoformat()

        if interval_hours:
            if interval_hours < 1 or interval_hours > 168:
                raise ValueError("interval_hours must be between 1 and 168")
            payload["interval_hours"] = interval_hours

        if filter_query:
            payload["filter"] = filter_query

        if export_fields:
            payload["export_fields"] = export_fields

        url = f"{self.BASE_URL}/bulk-exports"
        response = requests.post(url, headers=self.headers, json=payload)
        response.raise_for_status()

        return response.json()

    def get_export_status(self, export_id: str) -> Dict:
        """
        Get the status of an export job.

        Args:
            export_id: ID of the export job

        Returns:
            Dictionary containing export status information
        """
        url = f"{self.BASE_URL}/bulk-exports/{export_id}"
        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        return response.json()

    def list_exports(self) -> List[Dict]:
        """
        List all export jobs.

        Returns:
            List of export job dictionaries
        """
        url = f"{self.BASE_URL}/bulk-exports"
        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        return response.json()

    def list_export_runs(self, export_id: str) -> List[Dict]:
        """
        List all runs for a specific export job.

        Args:
            export_id: ID of the export job

        Returns:
            List of export run dictionaries
        """
        url = f"{self.BASE_URL}/bulk-exports/{export_id}/runs"
        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        return response.json()

    def cancel_export(self, export_id: str) -> Dict:
        """
        Cancel an export job.

        Args:
            export_id: ID of the export job

        Returns:
            Dictionary containing updated export information
        """
        url = f"{self.BASE_URL}/bulk-exports/{export_id}"
        payload = {"status": "Cancelled"}
        response = requests.patch(url, headers=self.headers, json=payload)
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
            Final export status dictionary

        Raises:
            TimeoutError: If export doesn't complete within timeout
        """
        start_time = time.time()

        while True:
            if time.time() - start_time > timeout:
                raise TimeoutError(
                    f"Export {export_id} did not complete within {timeout} seconds"
                )

            status = self.get_export_status(export_id)
            export_status = status.get("status")

            print(f"   Export status: {export_status}")

            if export_status in ["Completed", "Failed", "Cancelled"]:
                return status

            time.sleep(poll_interval)

    def _get_project_id(self, project_name: str) -> str:
        """
        Get the project ID (session_id) from project name.

        Args:
            project_name: Name of the project

        Returns:
            Project ID (UUID)
        """
        # Use LangSmith API to find project by name
        url = f"{self.BASE_URL}/sessions"
        params = {"name": project_name}
        response = requests.get(url, headers=self.headers, params=params)
        response.raise_for_status()

        sessions = response.json()
        if not sessions:
            raise ValueError(f"Project '{project_name}' not found")

        # Return the first matching project's ID
        return sessions[0]["id"]

    def has_runs(
        self,
        project_name: str,
        start_time: datetime,
        end_time: Optional[datetime] = None,
        filter_query: Optional[str] = None,
    ) -> bool:
        """
        Check if there are any runs matching the given criteria.

        Args:
            project_name: LangSmith project name
            start_time: Start time for filtering
            end_time: End time for filtering (optional)
            filter_query: Optional filter expression

        Returns:
            True if at least one run exists, False otherwise
        """
        session_id = self._get_project_id(project_name)

        url = f"{self.BASE_URL}/runs/query"
        payload = {
            "session": [session_id],
            "start_time": start_time.isoformat(),
            "limit": 1,  # We only need to check if at least one exists
        }

        if end_time:
            payload["end_time"] = end_time.isoformat()

        if filter_query:
            payload["filter"] = filter_query

        response = requests.post(url, headers=self.headers, json=payload)
        response.raise_for_status()

        result = response.json()
        # Check if any runs were returned
        runs = result.get("runs", [])
        return len(runs) > 0


def export_benchmark_traces(
    benchmark_id: str,
    start_time: datetime,
    end_time: datetime,
    project_name: str = "longcut-staging",
    bucket_name: str = "shortcut-trace-staging",
    bucket_region: Optional[str] = "us-west-1",
    s3_prefix: Optional[str] = None,
    wait_for_completion: bool = True,
    endpoint_url: Optional[str] = None,
    access_key_id: Optional[str] = None,
    secret_access_key: Optional[str] = None,
) -> Dict:
    """
    Export traces for a specific benchmark to S3 or GCS.

    Args:
        benchmark_id: Benchmark ID to filter traces
        start_time: Start time for export
        end_time: End time for export
        project_name: LangSmith project name
        bucket_name: S3/GCS bucket name
        bucket_region: AWS region (required for S3, omit for GCS)
        s3_prefix: Key prefix (defaults to benchmarks/{benchmark_id})
        wait_for_completion: Whether to wait for export to complete
        endpoint_url: Endpoint URL for GCS (e.g., 'https://storage.googleapis.com')
        access_key_id: Access key or GCS HMAC Access ID
        secret_access_key: Secret key or GCS HMAC Secret

    Returns:
        Dictionary with export information
    """
    storage_type = "GCS" if endpoint_url else "S3"
    print("=" * 80)
    print(f"LANGSMITH BATCH EXPORT TO {storage_type}")
    print("=" * 80)
    print(f"Benchmark ID: {benchmark_id}")
    print(f"Project: {project_name}")
    print(f"Time range: {start_time.isoformat()} to {end_time.isoformat()}")
    if endpoint_url:
        print(f"GCS Bucket: gs://{bucket_name}/{s3_prefix or benchmark_id}")
    else:
        print(f"S3 Bucket: s3://{bucket_name}/{s3_prefix or benchmark_id}")
    print()

    # Initialize exporter
    print("Initializing LangSmith bulk exporter...")
    exporter = LangSmithBulkExporter()

    # Use benchmark_id as default prefix
    if s3_prefix is None:
        s3_prefix = f"benchmarks/{benchmark_id}"

    # Create or reuse destination
    print(f"Setting up {storage_type} destination: {bucket_name}/{s3_prefix}")
    try:
        # Try to find existing destination first
        destinations = exporter.list_destinations()
        destination = None

        for dest in destinations:
            config = dest.get("config", {})
            # Match on bucket_name, prefix, and endpoint (for GCS)
            if (
                config.get("bucket_name") == bucket_name
                and config.get("prefix") == s3_prefix
                and config.get("endpoint_url") == endpoint_url
            ):
                destination = dest
                print(f"   Using existing destination: {dest['id']}")
                break

        if not destination:
            print("   Creating new destination...")
            destination = exporter.create_s3_destination(
                bucket_name=bucket_name,
                region=bucket_region,
                prefix=s3_prefix,
                display_name=f"Export for {benchmark_id}",
                endpoint_url=endpoint_url,
                access_key_id=access_key_id,
                secret_access_key=secret_access_key,
            )
            print(f"   Created destination: {destination['id']}")

    except Exception as e:
        print(f"Error setting up destination: {e}")
        raise

    # Build filter for benchmark
    filter_query = (
        f'and(eq(metadata_key, "client_id"), like(metadata_value, "%{benchmark_id}%"))'
    )
    print(f"Filter query: {filter_query}")

    # Check if there are any runs matching the criteria
    print("\nChecking for matching runs...")
    try:
        has_runs = exporter.has_runs(
            project_name=project_name,
            start_time=start_time,
            end_time=end_time,
            filter_query=filter_query,
        )

        if not has_runs:
            print("   No runs found matching criteria")
            print()
            print("=" * 80)
            print("⚠️  NO RUNS FOUND - Skipping export")
            print("=" * 80)
            print("No traces match the specified criteria.")
            print(
                "This benchmark may be empty or using a different metadata structure."
            )
            print()
            return {
                "status": "skipped",
                "reason": "no_runs_found",
                "benchmark_id": benchmark_id,
            }
        print("   Found runs matching criteria ✓")
        print()
    except Exception as e:
        # If check fails, proceed with export anyway (better to try than fail)
        print(f"   Warning: Could not verify runs exist: {e}")
        print(f"   Proceeding with export anyway...")
        print()

    # Create export
    print("Launching bulk export...")
    try:
        export = exporter.create_export(
            destination_id=destination["id"],
            project_name=project_name,
            start_time=start_time,
            end_time=end_time,
            filter_query=filter_query,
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

            if status == "Completed":
                print("\n" + "=" * 80)
                print("SUCCESS - Export completed!")
                print("=" * 80)
                print(f"Data exported to: s3://{bucket_name}/{s3_prefix}")
                print(f"Export ID: {export_id}")

                # Get export runs for details
                runs = exporter.list_export_runs(export_id)
                if runs:
                    print(f"Export runs: {len(runs)}")
                    for run in runs:
                        print(f"   Run {run.get('id')}: {run.get('status')}")
            else:
                print(f"\nExport finished with status: {status}")
                print(f"Details: {json.dumps(final_status, indent=2)}")

            return final_status

        except TimeoutError as e:
            print(f"\nWarning: {e}")
            print(
                "Export is still running. Check status later with export ID:",
                export_id,
            )
            return export

    else:
        print(f"\nExport launched successfully!")
        print(f"Export ID: {export_id}")
        print("Check status with:")
        print(f"   curl -H 'X-API-Key: $LANGSMITH_API_KEY' \\")
        print(
            f"        https://api.smith.langchain.com/api/v1/bulk-exports/{export_id}"
        )
        return export


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Batch export LangSmith traces to AWS S3 or Google Cloud Storage",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Export to AWS S3
  %(prog)s \\
    --benchmark-id benchmark_20251112_071952_6a1abc9b \\
    --start-time 2025-11-12T07:00:00Z \\
    --end-time 2025-11-12T10:00:00Z

  # Export to Google Cloud Storage
  %(prog)s \\
    --benchmark-id benchmark_20251112_071952_6a1abc9b \\
    --start-time 2025-11-12T07:00:00Z \\
    --end-time 2025-11-12T10:00:00Z \\
    --bucket langsmith-traces-prod \\
    --endpoint-url https://storage.googleapis.com \\
    --access-key GOOG1E... \\
    --secret-key YOUR_SECRET

Environment variables:
  LANGSMITH_API_KEY      Required: LangSmith API key
  LANGSMITH_TENANT_ID    Optional: Workspace ID

  For AWS S3:
  AWS_ACCESS_KEY_ID      AWS access key
  AWS_SECRET_ACCESS_KEY  AWS secret key

  For GCS:
  GCS_ACCESS_KEY_ID      GCS HMAC Access ID
  GCS_SECRET_ACCESS_KEY  GCS HMAC Secret
        """,
    )

    parser.add_argument(
        "--benchmark-id",
        required=True,
        help="Benchmark ID to export traces for",
    )
    parser.add_argument(
        "--start-time",
        required=True,
        help="Start time in ISO 8601 format (e.g., 2025-11-12T07:00:00Z)",
    )
    parser.add_argument(
        "--end-time",
        required=True,
        help="End time in ISO 8601 format (e.g., 2025-11-12T10:00:00Z)",
    )
    parser.add_argument(
        "--project-name",
        default="longcut-staging",
        help="LangSmith project name (default: longcut-staging)",
    )
    parser.add_argument(
        "--bucket",
        default="shortcut-trace-staging",
        help="Bucket name (default: shortcut-trace-staging)",
    )
    parser.add_argument(
        "--region",
        help="AWS region (e.g., us-west-1). Required for S3, omit for GCS",
    )
    parser.add_argument(
        "--prefix",
        help="Key prefix (default: benchmarks/{benchmark_id})",
    )
    parser.add_argument(
        "--endpoint-url",
        help="Endpoint URL for GCS (e.g., https://storage.googleapis.com)",
    )
    parser.add_argument(
        "--access-key",
        help="Access key ID (AWS) or HMAC Access ID (GCS)",
    )
    parser.add_argument(
        "--secret-key",
        help="Secret access key (AWS) or HMAC Secret (GCS)",
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Don't wait for export to complete",
    )

    args = parser.parse_args()

    # Validate LANGSMITH_API_KEY (required)
    if not os.getenv("LANGSMITH_API_KEY"):
        print("Error: LANGSMITH_API_KEY environment variable not set")
        print("Set it with: export LANGSMITH_API_KEY='your-key'")
        return 1

    # AWS credentials are optional - boto3 will try to get them from SSO/profile
    # The script will fail later with a better error if credentials can't be found

    # Parse timestamps
    try:
        start_time = datetime.fromisoformat(
            args.start_time.replace("Z", "+00:00")
        ).astimezone(timezone.utc)
        end_time = datetime.fromisoformat(
            args.end_time.replace("Z", "+00:00")
        ).astimezone(timezone.utc)
    except ValueError as e:
        print(f"Error parsing timestamps: {e}")
        print("Use ISO 8601 format: 2025-11-12T07:00:00Z")
        return 1

    # Run export
    try:
        export_benchmark_traces(
            benchmark_id=args.benchmark_id,
            start_time=start_time,
            end_time=end_time,
            project_name=args.project_name,
            bucket_name=args.bucket,
            bucket_region=args.region,
            s3_prefix=args.prefix,
            wait_for_completion=not args.no_wait,
            endpoint_url=args.endpoint_url,
            access_key_id=args.access_key,
            secret_access_key=args.secret_key,
        )
        return 0

    except Exception as e:
        print(f"\nError: {e}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
