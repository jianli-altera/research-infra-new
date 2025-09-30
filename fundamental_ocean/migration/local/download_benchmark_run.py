#!/usr/bin/env python3
"""
Download and migrate a specific benchmark run from GCS.
Builds on top of migrate.py to provide a complete workflow for downloading and processing benchmark runs.
Supports retrieving runs from both 'task/' and 'benchmark_runs/' folder structures.

Usage:
    uv run python fundamental_ocean/migration/local/download_benchmark_run.py --list                                    # List available benchmark runs
    uv run python fundamental_ocean/migration/local/download_benchmark_run.py --list --source task                     # List only from task/ folder
    uv run python fundamental_ocean/migration/local/download_benchmark_run.py --download benchmark_20250905_173344_986a1a5c  # Download specific run
    uv run python fundamental_ocean/migration/local/download_benchmark_run.py --migrate /path/to/downloaded/data        # Migrate downloaded data
    uv run python fundamental_ocean/migration/local/download_benchmark_run.py --full benchmark_20250905_173344_986a1a5c # Download and migrate in one step
"""

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional, Dict
from datetime import datetime

# Import existing utilities
from fundamental_ocean.migration.utils.gcs_utils import (
    read_json_from_gcs,
    create_gcs_client,
)
from fundamental_ocean.migration.local.gcs import download_folder_from_gcs
from fundamental_ocean.migration.local.migrate import migrate_all_tasks
from fundamental_ocean.config import get_gcs_bucket


class BenchmarkRunDownloader:
    """Downloads and processes benchmark runs from GCS."""

    def __init__(
        self,
        bucket_name: Optional[str] = None,
        local_base_dir: str = "./benchmark_runs",
        source_folders: Optional[List[str]] = None,
    ):
        self.bucket_name = bucket_name or get_gcs_bucket()
        self.local_base_dir = Path(local_base_dir)
        self.storage_client = create_gcs_client()
        # Possible folder prefixes where benchmark runs can be found
        if source_folders:
            self.folder_prefixes = [
                f"{folder}/" if not folder.endswith("/") else folder
                for folder in source_folders
            ]
        else:
            self.folder_prefixes = ["task/", "benchmark_runs/"]

    def _find_benchmark_run_location(self, benchmark_run_id: str) -> Optional[str]:
        """Find which folder prefix contains the specified benchmark run."""
        bucket = self.storage_client.bucket(self.bucket_name)

        for prefix in self.folder_prefixes:
            folder_path = f"{prefix}{benchmark_run_id}"
            # Check if any blobs exist with this prefix
            blobs = list(bucket.list_blobs(prefix=folder_path, max_results=1))
            if blobs:
                return prefix

        return None

    def _extract_benchmark_id_from_path(
        self, blob_name: str, prefix: str
    ) -> Optional[str]:
        """Extract benchmark ID from a blob path given the folder prefix."""
        path_parts = blob_name.split("/")

        if prefix == "task/":
            # For task/ structure: task/folder_name/...
            if len(path_parts) >= 2:
                return path_parts[1]
        elif prefix == "benchmark_runs/":
            # For benchmark_runs/ structure: benchmark_runs/folder_name/...
            if len(path_parts) >= 2:
                return path_parts[1]

        return None

    def list_available_benchmark_runs(
        self, days_back: Optional[int] = None
    ) -> List[str]:
        """List all available benchmark runs in GCS from both 'task/' and 'benchmark_runs/' folders."""
        print(f"🔍 Scanning GCS bucket '{self.bucket_name}' for benchmark runs...")

        bucket = self.storage_client.bucket(self.bucket_name)
        benchmark_runs = set()

        # Search in both possible folder structures
        for prefix in self.folder_prefixes:
            print(f"    Checking {prefix}...")
            blobs = bucket.list_blobs(prefix=prefix, delimiter="/")

            # Get all folder names (prefixes) under this directory
            for page in blobs.pages:
                # Add folder names from prefixes (these are the directories)
                for folder_prefix in page.prefixes:
                    # Extract just the folder name from the full prefix
                    folder_name = folder_prefix.rstrip("/").split("/")[-1]
                    if folder_name:  # Only add non-empty folder names
                        benchmark_runs.add(folder_name)

        sorted_runs = sorted(list(benchmark_runs), reverse=True)  # Most recent first

        print(f"📊 Found {len(sorted_runs)} benchmark runs:")
        for i, run_id in enumerate(sorted_runs[:10]):  # Show first 10
            print(f"  {i + 1:2d}. {run_id}")

        if len(sorted_runs) > 10:
            print(f"     ... and {len(sorted_runs) - 10} more")

        return sorted_runs

    def get_benchmark_run_info(self, benchmark_run_id: str) -> Dict:
        """Get detailed information about a specific benchmark run."""
        print(f"📋 Getting info for benchmark run: {benchmark_run_id}")

        # Find which folder structure contains this benchmark run
        location_prefix = self._find_benchmark_run_location(benchmark_run_id)
        if not location_prefix:
            raise ValueError(
                f"Benchmark run '{benchmark_run_id}' not found in any known location"
            )

        folder_prefix = f"{location_prefix}{benchmark_run_id}"
        bucket = self.storage_client.bucket(self.bucket_name)
        blobs = list(bucket.list_blobs(prefix=folder_prefix))

        # Count tasks and get sample task info
        task_folders = set()
        total_files = len(blobs)

        for blob in blobs:
            path_parts = blob.name.split("/")
            if len(path_parts) >= 3:
                # Both structures have: prefix/benchmark_id/task_name/...
                task_folder = "/".join(path_parts[:3])  # prefix/benchmark_id/task_name
                task_folders.add(task_folder)

        # Get metadata from first task if available
        sample_metadata = {}
        if task_folders:
            sample_task = sorted(task_folders)[0]
            # Try to read a task definition file
            task_blobs = [
                b
                for b in blobs
                if b.name.startswith(f"{sample_task}/task_")
                and not b.name.endswith("_result.json")
            ]
            if task_blobs:
                task_data = read_json_from_gcs(self.bucket_name, task_blobs[0].name)
                if task_data:
                    sample_metadata = {
                        "model": task_data.get("model"),
                        "request_id": task_data.get("request_id"),
                        "created_at": task_data.get("created_at"),
                    }

        info = {
            "benchmark_run_id": benchmark_run_id,
            "total_files": total_files,
            "task_count": len(task_folders),
            "gcs_path": f"gs://{self.bucket_name}/{folder_prefix}",
            "metadata": sample_metadata,
        }

        return info

    def download_benchmark_run(
        self, benchmark_run_id: str, local_dir: Optional[str] = None
    ) -> Path:
        """Download a specific benchmark run from GCS."""
        if local_dir is None:
            local_path = self.local_base_dir / benchmark_run_id
        else:
            local_path = Path(local_dir)

        # Find which folder structure contains this benchmark run
        location_prefix = self._find_benchmark_run_location(benchmark_run_id)
        if not location_prefix:
            raise ValueError(
                f"Benchmark run '{benchmark_run_id}' not found in any known location"
            )

        folder_prefix = f"{location_prefix}{benchmark_run_id}"

        print(f"📥 Downloading benchmark run: {benchmark_run_id}")
        print(f"    From: gs://{self.bucket_name}/{folder_prefix}")
        print(f"    To: {local_path}")

        # Create local directory
        local_path.mkdir(parents=True, exist_ok=True)

        # Download all files for this benchmark run
        download_folder_from_gcs(
            bucket_name=self.bucket_name,
            folder_prefix=folder_prefix,
            local_destination=str(local_path),
        )

        # Create a metadata file with download info
        metadata = {
            "benchmark_run_id": benchmark_run_id,
            "downloaded_at": datetime.now().isoformat(),
            "gcs_source": f"gs://{self.bucket_name}/{folder_prefix}",
            "local_path": str(local_path),
        }

        metadata_file = local_path / "download_metadata.json"
        with open(metadata_file, "w") as f:
            json.dump(metadata, f, indent=2)

        print(f"✅ Download complete! Data saved to: {local_path}")
        return local_path

    def migrate_downloaded_run(
        self, local_dir: Path, output_file: Optional[str] = None
    ) -> str:
        """Migrate downloaded benchmark run data using migrate.py functionality."""
        if output_file is None:
            output_file = str(local_dir / "migrated_data.json")
        else:
            output_file = str(Path(output_file))

        print(f"🔄 Migrating downloaded data from: {local_dir}")
        print(f"    Output file: {output_file}")

        # Use the existing migration functionality
        migrate_all_tasks(str(local_dir), output_file)

        return output_file

    def download_and_migrate(
        self, benchmark_run_id: str, local_dir: Optional[str] = None
    ) -> Dict[str, str]:
        """Download and migrate a benchmark run in one step."""
        print(f"🚀 Starting full download and migration for: {benchmark_run_id}")

        # Download
        downloaded_path = self.download_benchmark_run(benchmark_run_id, local_dir)

        # Migrate
        migrated_file = self.migrate_downloaded_run(downloaded_path)

        result = {
            "benchmark_run_id": benchmark_run_id,
            "downloaded_to": str(downloaded_path),
            "migrated_to": migrated_file,
        }

        print("🎉 Complete! Results:")
        print(f"    Downloaded to: {result['downloaded_to']}")
        print(f"    Migrated to: {result['migrated_to']}")

        return result


def main():
    parser = argparse.ArgumentParser(
        description="Download and migrate benchmark runs from GCS",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --list
  %(prog)s --list --source task                                    # Only list from task/ folder
  %(prog)s --list --source benchmark_runs                          # Only list from benchmark_runs/ folder
  %(prog)s --info benchmark_20250905_173344_986a1a5c
  %(prog)s --download benchmark_20250905_173344_986a1a5c
  %(prog)s --download benchmark_20250905_173344_986a1a5c --output ./my_data
  %(prog)s --migrate ./benchmark_runs/benchmark_20250905_173344_986a1a5c
  %(prog)s --full benchmark_20250905_173344_986a1a5c
        """,
    )

    parser.add_argument(
        "--list", action="store_true", help="List available benchmark runs"
    )
    parser.add_argument(
        "--info", metavar="RUN_ID", help="Get info about a specific benchmark run"
    )
    parser.add_argument(
        "--download", metavar="RUN_ID", help="Download a specific benchmark run"
    )
    parser.add_argument(
        "--migrate", metavar="LOCAL_DIR", help="Migrate already downloaded data"
    )
    parser.add_argument(
        "--full", metavar="RUN_ID", help="Download and migrate in one step"
    )
    parser.add_argument(
        "--output", metavar="PATH", help="Output directory for downloads"
    )
    parser.add_argument(
        "--bucket", metavar="BUCKET", help="GCS bucket name (default from config)"
    )
    parser.add_argument("--days-back", type=int, help="Only show runs from last N days")
    parser.add_argument(
        "--source",
        metavar="FOLDER",
        choices=["task", "benchmark_runs", "both"],
        default="both",
        help="Source folder to search: 'task', 'benchmark_runs', or 'both' (default: both)",
    )

    args = parser.parse_args()

    # Determine source folders based on the --source argument
    if args.source == "both":
        source_folders = None  # Use default (both task and benchmark_runs)
    elif args.source == "task":
        source_folders = ["task"]
    elif args.source == "benchmark_runs":
        source_folders = ["benchmark_runs"]
    else:
        source_folders = None

    # Initialize downloader
    downloader = BenchmarkRunDownloader(
        bucket_name=args.bucket, source_folders=source_folders
    )

    try:
        if args.list:
            runs = downloader.list_available_benchmark_runs(days_back=args.days_back)
            if not runs:
                print("No benchmark runs found.")
                return

        elif args.info:
            info = downloader.get_benchmark_run_info(args.info)
            print("\n📋 Benchmark Run Information:")
            print(f"  ID: {info['benchmark_run_id']}")
            print(f"  Tasks: {info['task_count']}")
            print(f"  Total files: {info['total_files']}")
            print(f"  GCS path: {info['gcs_path']}")
            if info["metadata"]:
                print(f"  Model: {info['metadata'].get('model', 'N/A')}")
                print(f"  Created: {info['metadata'].get('created_at', 'N/A')}")

        elif args.download:
            local_dir = args.output
            downloaded_path = downloader.download_benchmark_run(
                args.download, local_dir
            )

        elif args.migrate:
            local_dir = Path(args.migrate)
            if not local_dir.exists():
                print(f"❌ Directory not found: {local_dir}")
                sys.exit(1)
            output_file = args.output
            migrated_file = downloader.migrate_downloaded_run(local_dir, output_file)

        elif args.full:
            local_dir = args.output
            result = downloader.download_and_migrate(args.full, local_dir)

        else:
            parser.print_help()

    except KeyboardInterrupt:
        print("\n⚠️  Operation cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
