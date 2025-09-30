#!/usr/bin/env python3
"""
Process LangSmith bulk export Parquet files and save to PostgreSQL.

Usage:
  uv run python fundamental_ocean/migration/process_bulk_export.py --s3-path s3://bucket/prefix/export_id=xxx
  uv run python fundamental_ocean/migration/process_bulk_export.py --local-path /path/to/parquet/files
  uv run python fundamental_ocean/migration/process_bulk_export.py --s3-path gs://bucket/prefix --endpoint-url https://storage.googleapis.com
"""

import argparse
import os
from typing import Dict, List, Any, Optional
import pyarrow.parquet as pq
import pyarrow.fs as fs
from dotenv import load_dotenv
import json

from fundamental_ocean.migration.langsmith_export.langsmith_utils.thread_processor import (
    process_runs_batch_to_threads,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.db_saver import (
    LangSmithDBSaver,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.file_saver import (
    save_threads_to_files,
)

load_dotenv()


class BulkExportProcessor:
    """Process bulk exported Parquet files from LangSmith."""

    def __init__(self, save_to_db: bool = False, save_to_files: bool = True):
        self.save_to_db = save_to_db
        self.save_to_files = save_to_files

        if self.save_to_db:
            self.db_saver = LangSmithDBSaver()

    def process_s3_export(
        self,
        s3_path: str,
        endpoint_url: Optional[str] = None,
        error_threshold: float = 80.0,
        limit: Optional[int] = None,
    ) -> Dict[str, List[Dict]]:
        """Process Parquet files from S3."""
        # Parse S3 path
        if s3_path.startswith("s3://"):
            bucket_and_key = s3_path[5:]
        elif s3_path.startswith("gs://"):
            bucket_and_key = s3_path[5:]
        else:
            raise ValueError("S3 path must start with s3:// or gs://")

        parts = bucket_and_key.split("/", 1)
        bucket = parts[0]
        prefix = parts[1] if len(parts) > 1 else ""

        # Set up filesystem
        if s3_path.startswith("gs://"):
            # Use GCS filesystem for Google Cloud Storage
            try:
                import pyarrow.fs as fs

                fs_s3 = fs.GcsFileSystem()
            except Exception as e:
                print(f"⚠️  Failed to use native GCS filesystem: {e}")
                print("   Falling back to S3-compatible mode...")
                # Fallback to S3-compatible mode with HMAC keys
                fs_s3 = fs.S3FileSystem(
                    endpoint_override="https://storage.googleapis.com",
                    access_key=os.getenv("GCS_ACCESS_KEY_ID")
                    or os.getenv("AWS_ACCESS_KEY_ID"),
                    secret_key=os.getenv("GCS_SECRET_ACCESS_KEY")
                    or os.getenv("AWS_SECRET_ACCESS_KEY"),
                )
        elif endpoint_url:
            # For other S3-compatible systems
            fs_s3 = fs.S3FileSystem(
                endpoint_override=endpoint_url,
                access_key=os.getenv("AWS_ACCESS_KEY_ID"),
                secret_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
            )
        else:
            # For AWS S3
            fs_s3 = fs.S3FileSystem(
                region=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
                access_key=os.getenv("AWS_ACCESS_KEY_ID"),
                secret_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
            )

        # Find all Parquet files
        file_info = fs_s3.get_file_info(
            fs.FileSelector(f"{bucket}/{prefix}", recursive=True)
        )
        parquet_files = [
            f.path
            for f in file_info
            if f.path.endswith(".parquet") and f.type == fs.FileType.File
        ]

        print(f"📁 Found {len(parquet_files)} Parquet files to process")

        return self._process_parquet_files(parquet_files, fs_s3, error_threshold, limit)

    def process_local_export(
        self,
        local_path: str,
        error_threshold: float = 80.0,
        limit: Optional[int] = None,
    ) -> Dict[str, List[Dict]]:
        """Process Parquet files from local directory."""
        # Find all Parquet files
        parquet_files = []
        for root, _, files in os.walk(local_path):
            for file in files:
                if file.endswith(".parquet"):
                    parquet_files.append(os.path.join(root, file))

        print(f"📁 Found {len(parquet_files)} Parquet files to process")

        # Use local filesystem
        fs_local = fs.LocalFileSystem()

        return self._process_parquet_files(
            parquet_files, fs_local, error_threshold, limit
        )

    def _process_parquet_files(
        self,
        parquet_files: List[str],
        filesystem: Any,
        error_threshold: float,
        limit: Optional[int],
    ) -> Dict[str, List[Dict]]:
        """Process a list of Parquet files."""
        all_threads = {}
        total_runs_processed = 0

        for i, file_path in enumerate(parquet_files):
            print(
                f"\n📄 Processing file {i + 1}/{len(parquet_files)}: {os.path.basename(file_path)}"
            )

            # Read Parquet file
            table = pq.read_table(file_path, filesystem=filesystem)
            df = table.to_pandas()

            print(f"   Rows in file: {len(df)}")

            # Convert DataFrame rows to run dictionaries
            runs = []
            for _, row in df.iterrows():
                run_dict = row.to_dict()

                # Parse JSON fields if they're stored as strings
                for field in [
                    "inputs",
                    "outputs",
                    "extra",
                    "metadata",
                    "tags",
                    "serialized",
                ]:
                    if field in run_dict and isinstance(run_dict[field], str):
                        try:
                            run_dict[field] = json.loads(run_dict[field])
                        except (json.JSONDecodeError, TypeError):
                            pass

                runs.append(run_dict)

            # Process runs into threads
            threads = process_runs_batch_to_threads(runs, error_threshold)

            # Merge with existing threads
            for trace_id, thread_runs in threads.items():
                if trace_id not in all_threads:
                    all_threads[trace_id] = []
                all_threads[trace_id].extend(thread_runs)

            total_runs_processed += len(runs)
            print(f"   Threads found: {len(threads)}")
            print(f"   Total threads so far: {len(all_threads)}")

            # Check if we've reached the limit
            if limit and len(all_threads) >= limit:
                print(f"\n🎯 Reached limit of {limit} threads - stopping early")
                # Trim to exact limit
                all_threads = dict(list(all_threads.items())[:limit])
                break

        print("\n📊 Processing complete:")
        print(f"   Total runs processed: {total_runs_processed}")
        print(f"   Total threads extracted: {len(all_threads)}")

        # Save results
        if self.save_to_db:
            print("\n💾 Saving to database...")
            self.db_saver.save_threads_to_db(all_threads)

        if self.save_to_files:
            print("\n📝 Saving to files...")
            # Extract project name from first thread if available
            project_name = "bulk_export"
            if all_threads:
                first_thread = next(iter(all_threads.values()))
                if first_thread and "metadata" in first_thread[0]:
                    project_name = first_thread[0]["metadata"].get(
                        "LANGSMITH_PROJECT", "bulk_export"
                    )

            save_threads_to_files(all_threads, project_name)

        return all_threads


def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(
        description="Process LangSmith bulk export Parquet files"
    )

    # Input source
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--s3-path", help="S3 path to export (s3://bucket/prefix or gs://bucket/prefix)"
    )
    group.add_argument("--local-path", help="Local directory containing Parquet files")

    # S3 options
    parser.add_argument("--endpoint-url", help="S3 endpoint URL (for GCS/MinIO)")

    # Processing options
    parser.add_argument(
        "--error-threshold",
        type=float,
        default=80.0,
        help="Error percentage threshold (default: 80%%)",
    )
    parser.add_argument("--limit", type=int, help="Max number of threads to process")

    # Output options
    parser.add_argument(
        "--save-to-db", action="store_true", help="Save to PostgreSQL database"
    )
    parser.add_argument(
        "--no-save-to-files", action="store_true", help="Don't save to JSON files"
    )

    args = parser.parse_args()

    processor = BulkExportProcessor(
        save_to_db=args.save_to_db, save_to_files=not args.no_save_to_files
    )

    if args.s3_path:
        processor.process_s3_export(
            s3_path=args.s3_path,
            endpoint_url=args.endpoint_url,
            error_threshold=args.error_threshold,
            limit=args.limit,
        )
    else:
        processor.process_local_export(
            local_path=args.local_path,
            error_threshold=args.error_threshold,
            limit=args.limit,
        )


if __name__ == "__main__":
    main()
