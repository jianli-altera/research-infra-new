#!/usr/bin/env python3
"""
Bulk export LangSmith traces using the bulk export API.

Usage:
  uv run python fundamental_ocean/migration/langsmith_export/langsmith_bulk_export.py --project longcut-benchmark --days 10
  uv run python fundamental_ocean/migration/langsmith_export/langsmith_bulk_export.py --project longcut-benchmark --start-date 2025-09-01 --end-date 2025-09-30
  uv run python fundamental_ocean/migration/langsmith_export/langsmith_bulk_export.py --check-export <export_id>
  uv run python fundamental_ocean/migration/langsmith_export/langsmith_bulk_export.py --list-exports
"""

import argparse
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import requests
from dotenv import load_dotenv

load_dotenv()


class LangSmithBulkExporter:
    """
    Interface to LangSmith's Bulk Export API for exporting trace data without rate limits.

    Creates export destinations (S3/GCS bucket configurations), triggers bulk export jobs
    for specified time ranges, and polls for completion. LangSmith exports data to your
    cloud storage as Parquet files (gs://bucket/prefix/export_id=<uuid>/*.parquet).

    Uses separate, higher rate limits than the standard Client API and doesn't require
    pagination. Pair with LangsmithBulkExportToOcean to process the exported Parquet files.
    """

    def __init__(self, project: str):
        self.api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
        if project == "longcut-staging":
            self.workspace_id = os.getenv("STAGING_WORKSPACE_ID")
        else:
            self.workspace_id = os.getenv("PROD_WORKSPACE_ID")

        if project == "longcut-staging":
            self.project_id = os.getenv("LONGCUT_STAGING_PROJECT_ID")
        else:
            self.project_id = os.getenv("LONGCUT_BENCHMARK_PROJECT_ID")

        self.api_url = os.getenv("LANGSMITH_API_URL", "https://api.smith.langchain.com")

        if not self.api_key:
            raise ValueError("LANGSMITH_API_KEY or LANGCHAIN_API_KEY must be set")
        if not self.workspace_id:
            raise ValueError(
                "LANGSMITH_WORKSPACE_ID or LANGCHAIN_WORKSPACE_ID must be set"
            )

        self.headers = {
            "Content-Type": "application/json",
            "X-API-Key": self.api_key,
            "X-Tenant-Id": self.workspace_id,
        }

        print(f"🔑 Using API Key: {self.api_key[:10]}...")
        print(f"🏢 Using Workspace ID: {self.workspace_id}")

    def create_destination(self, destination_config: Dict[str, Any]) -> str:
        """Create a bulk export destination."""
        url = f"{self.api_url}/api/v1/bulk-exports/destinations"

        print("\n📤 Creating destination with config:")
        print(f"   Type: {destination_config.get('destination_type')}")
        print(f"   Bucket: {destination_config.get('config', {}).get('bucket_name')}")
        print(
            f"   Endpoint: {destination_config.get('config', {}).get('endpoint_url', 'Not specified')}"
        )
        print(
            f"   Region: {destination_config.get('config', {}).get('region', 'Not specified')}"
        )

        response = requests.post(url, headers=self.headers, json=destination_config)

        if response.status_code != 200:
            print(f"\n❌ Error creating destination: {response.status_code}")
            print(f"   Response: {response.text}")

        response.raise_for_status()

        result = response.json()
        print(f"✅ Created destination: {result['id']}")
        return result["id"]

    def list_destinations(self) -> List[Dict[str, Any]]:
        """List all bulk export destinations."""
        url = f"{self.api_url}/api/v1/bulk-exports/destinations"

        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        return response.json()

    def find_destination_by_bucket(self, bucket_name: str) -> Optional[str]:
        """Find an existing destination ID by bucket name."""
        destinations = self.list_destinations()

        for dest in destinations:
            if dest.get("config", {}).get("bucket_name") == bucket_name:
                print(
                    f"✅ Found existing destination for bucket '{bucket_name}': {dest['id']}"
                )
                return dest["id"]

        return None

    def create_export(
        self,
        destination_id: str,
        start_time: datetime,
        end_time: datetime,
        filter_expression: Optional[str] = None,
        wait_for_completion: bool = True,
    ) -> str:
        """Create a bulk export job."""
        url = f"{self.api_url}/api/v1/bulk-exports"

        export_config = {
            "bulk_export_destination_id": destination_id,
            "session_id": self.project_id,  # Project UUID (not name)
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
        }

        if filter_expression:
            export_config["filter"] = filter_expression

        print("\n🔍 Creating export with config:")
        print(f"   URL: {url}")
        print(f"   Config: {export_config}")

        response = requests.post(url, headers=self.headers, json=export_config)

        if response.status_code != 200:
            print(f"\n❌ Error creating export: {response.status_code}")
            print(f"   Response: {response.text}")

        response.raise_for_status()

        result = response.json()
        export_id = result["id"]
        print(f"✅ Created export job: {export_id}")
        print(f"   Project UUID: {self.project_id}")
        print(f"   Time range: {start_time.isoformat()} to {end_time.isoformat()}")

        if wait_for_completion:
            self._wait_for_export(export_id)

        return export_id

    def _wait_for_export(self, export_id: str, check_interval: int = 30):
        """Wait for an export to complete."""
        print(f"\n⏳ Waiting for export {export_id} to complete...")
        print("   (This may take several minutes depending on data size)")

        while True:
            status = self.get_export_status(export_id)
            current_status = status.get("status", "Unknown")

            if current_status == "Completed":
                print("\n✅ Export completed successfully!")
                self._print_export_summary(status)
                break
            elif current_status in ["Failed", "Cancelled"]:
                print(f"\n❌ Export {current_status.lower()}")
                if status.get("error"):
                    print(f"   Error: {status['error']}")
                break
            else:
                print(
                    f"   Status: {current_status} (checking again in {check_interval}s...)",
                    end="\r",
                )
                time.sleep(check_interval)

    def get_export_stats(self, export_id: str) -> tuple[int, int, int]:
        """
        Get statistics for a completed export.
        
        Args:
            export_id: The export ID to get stats for
            
        Returns:
            Tuple of (total_rows, total_files, num_partitions)
        """
        runs = self.list_export_runs(export_id)
        
        total_rows = 0
        total_files = 0
        for run in runs:
            result = run.get("metadata", {}).get("result", {})
            if result:
                total_rows += result.get("rows_written", 0)
                exported_files = result.get("exported_files", [])
                total_files += len(exported_files)
        
        return total_rows, total_files, len(runs)

    def _print_export_summary(self, export_status: Dict[str, Any]):
        """Print a summary of the completed export."""
        export_id = export_status["id"]
        total_rows, total_files, num_partitions = self.get_export_stats(export_id)

        print("\n📊 Export Summary:")
        print(f"   Total rows exported: {total_rows:,}")
        print(f"   Total files created: {total_files}")
        print(f"   Number of partitions: {num_partitions}")

        if export_status.get("destination_type") == "s3":
            config = export_status.get("destination_config", {})
            bucket = config.get("bucket_name", "Unknown")
            prefix = config.get("prefix", "")
            export_id = export_status["id"]

            print("\n📁 Data Location:")
            print(f"   Bucket: {bucket}")
            print(f"   Path: {prefix}/export_id={export_id}/")

    def get_export_status(self, export_id: str) -> Dict[str, Any]:
        """Get the status of an export job."""
        url = f"{self.api_url}/api/v1/bulk-exports/{export_id}"

        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        return response.json()

    def list_exports(self) -> List[Dict[str, Any]]:
        """List all export jobs."""
        url = f"{self.api_url}/api/v1/bulk-exports"

        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        return response.json()

    def list_export_runs(self, export_id: str) -> List[Dict[str, Any]]:
        """List all runs for a specific export."""
        url = f"{self.api_url}/api/v1/bulk-exports/{export_id}/runs"

        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        return response.json()

    def cancel_export(self, export_id: str):
        """Cancel an export job."""
        url = f"{self.api_url}/api/v1/bulk-exports/{export_id}"

        response = requests.patch(
            url, headers=self.headers, json={"status": "Cancelled"}
        )
        response.raise_for_status()

        print(f"✅ Export {export_id} cancelled")


def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(description="Bulk export LangSmith traces")

    # Export creation arguments
    parser.add_argument("--project", help="Project name to export")
    parser.add_argument("--days", type=int, help="Days to look back from today")
    parser.add_argument("--start-date", help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end-date", help="End date (YYYY-MM-DD)")
    parser.add_argument("--filter", help="Filter expression for traces")
    parser.add_argument(
        "--no-wait", action="store_true", help="Don't wait for export completion"
    )

    # Destination arguments
    parser.add_argument("--destination-id", help="Existing destination ID to use")
    parser.add_argument("--bucket", help="S3 bucket name (creates new destination)")
    parser.add_argument("--prefix", default="langsmith_exports", help="S3 prefix")
    parser.add_argument("--region", default="us-east-1", help="AWS region")
    parser.add_argument("--endpoint-url", help="S3 endpoint URL (for GCS/MinIO)")

    # Management arguments
    parser.add_argument("--check-export", help="Check status of specific export")
    parser.add_argument("--list-exports", action="store_true", help="List all exports")
    parser.add_argument(
        "--list-destinations", action="store_true", help="List all destinations"
    )
    parser.add_argument("--cancel-export", help="Cancel specific export")

    args = parser.parse_args()

    exporter = LangSmithBulkExporter(project=args.project)

    # Handle management commands
    if args.list_exports:
        exports = exporter.list_exports()
        print(f"\n📋 Found {len(exports)} exports:")
        for export in exports:
            print(f"\n   ID: {export['id']}")
            print(f"   Status: {export.get('status', 'Unknown')}")
            print(f"   Created: {export.get('created_at', 'Unknown')}")
            print(f"   Project: {export.get('session_id', 'Unknown')}")
        return

    if args.list_destinations:
        destinations = exporter.list_destinations()
        print(f"\n📋 Found {len(destinations)} destinations:")
        for dest in destinations:
            print(f"\n   ID: {dest['id']}")
            print(f"   Name: {dest.get('display_name', 'Unknown')}")
            print(f"   Type: {dest.get('destination_type', 'Unknown')}")
            if dest.get("config"):
                print(f"   Bucket: {dest['config'].get('bucket_name', 'Unknown')}")
        return

    if args.check_export:
        status = exporter.get_export_status(args.check_export)
        print(f"\n📊 Export Status for {args.check_export}:")
        print(f"   Status: {status.get('status', 'Unknown')}")
        print(f"   Created: {status.get('created_at', 'Unknown')}")
        print(f"   Project: {status.get('session_id', 'Unknown')}")

        if status.get("status") == "Completed":
            exporter._print_export_summary(status)
        return

    if args.cancel_export:
        exporter.cancel_export(args.cancel_export)
        return

    # Handle export creation
    if not args.project:
        parser.error("--project is required for creating exports")

    # Determine time range
    if args.start_date and args.end_date:
        start_time = datetime.fromisoformat(args.start_date).replace(
            tzinfo=timezone.utc
        )
        end_time = datetime.fromisoformat(args.end_date).replace(tzinfo=timezone.utc)
    elif args.days:
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(days=args.days)
    else:
        parser.error(
            "Either --days or both --start-date and --end-date must be specified"
        )

    # Get or create destination
    if args.destination_id:
        destination_id = args.destination_id
    elif args.bucket:
        # Check if a destination already exists for this bucket
        existing_destinations = exporter.list_destinations()
        matching_destination = None

        for dest in existing_destinations:
            if (
                dest.get("config", {}).get("bucket_name") == args.bucket
                and dest.get("config", {}).get("prefix") == args.prefix
            ):
                matching_destination = dest
                break

        if matching_destination:
            destination_id = matching_destination["id"]
            print(f"\n♻️  Using existing destination: {destination_id}")
            print(f"   Name: {matching_destination.get('display_name', 'Unknown')}")
            print(f"   Bucket: {args.bucket}")
            print(f"   Prefix: {args.prefix}")
        else:
            # Create a new destination only if one doesn't exist
            print(
                f"\n🆕 No existing destination found for bucket '{args.bucket}' with prefix '{args.prefix}'"
            )
            print("   Creating new destination...")

            # Support both AWS and GCS credentials
            access_key = os.getenv("GCP_ACCESS_KEY")
            secret_key = os.getenv("GCP_ACCESS_SECRET_KEY")
            if not access_key or not secret_key:
                print("Provide GCP_ACCESS_KEY and GCP_ACCESS_SECRET_KEY in .env")
                parser.error("Missing required GCS credentials")

            destination_config = {
                "destination_type": "s3",
                "display_name": f"LangSmith Export - {args.bucket}",
                "config": {
                    "bucket_name": args.bucket,
                    "prefix": args.prefix,
                },
                "credentials": {
                    "access_key_id": access_key,
                    "secret_access_key": secret_key,
                },
            }

            if args.endpoint_url:
                destination_config["config"]["endpoint_url"] = args.endpoint_url
                # For GCS, we don't need to specify a region
                if "storage.googleapis.com" in args.endpoint_url:
                    # GCS doesn't use regions in the same way as AWS
                    pass
                else:
                    destination_config["config"]["region"] = args.region
            else:
                destination_config["config"]["region"] = args.region

            destination_id = exporter.create_destination(destination_config)
    else:
        # List existing destinations and prompt
        destinations = exporter.list_destinations()
        if not destinations:
            parser.error(
                "No destinations found. Create one with --bucket or specify --destination-id"
            )

        print("\n📋 Available destinations:")
        for i, dest in enumerate(destinations):
            print(f"   {i + 1}. {dest['display_name']} ({dest['id']})")

        choice = input("\nSelect destination (1-{}): ".format(len(destinations)))
        try:
            destination_id = destinations[int(choice) - 1]["id"]
        except (ValueError, IndexError):
            parser.error("Invalid destination selection")

    # Create the export
    export_id = exporter.create_export(
        destination_id=destination_id,
        start_time=start_time,
        end_time=end_time,
        filter_expression=args.filter,
        wait_for_completion=not args.no_wait,
    )

    print(f"\n✨ Export ID: {export_id}")


if __name__ == "__main__":
    main()
