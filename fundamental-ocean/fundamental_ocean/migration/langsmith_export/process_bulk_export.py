#!/usr/bin/env python3
"""
Process LangSmith bulk export Parquet files and save to PostgreSQL.

Usage:
  uv run python fundamental_ocean/migration/process_bulk_export.py --s3-path s3://bucket/prefix/export_id=xxx
  uv run python fundamental_ocean/migration/process_bulk_export.py --local-path /path/to/parquet/files
  uv run python fundamental_ocean/migration/process_bulk_export.py --s3-path gs://bucket/prefix --endpoint-url https://storage.googleapis.com
"""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional

import pandas as pd
import pyarrow as pa
import pyarrow.fs as fs
import pyarrow.parquet as pq
from dotenv import load_dotenv
from fundamental_ocean.migration.langsmith_export.langsmith_utils.db_operations import (
    save_threads_to_database,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.file_saver import (
    save_threads_to_files,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.thread_builder import (
    process_batch_to_threads,
)

load_dotenv()


class LangsmithBulkExportToOcean:
    """
    Process Parquet files from LangSmith bulk exports and save to PostgreSQL.

    Reads Parquet files from cloud storage (GCS/S3), converts them to run dictionaries,
    groups runs by trace_id into threads, and filters by error threshold. Uses the same
    processing pipeline as the main fetch function (process_batch_to_threads
    and save_threads_to_database), so data ends up in the same database format.

    Args:
        save_to_db: If True, save processed threads to PostgreSQL
        save_to_files: If True, save processed threads to local JSON files
        post_save_callback: Optional callback function(threads: Dict) called after saving each file
    """

    def __init__(
        self,
        save_to_db: bool = False,
        save_to_files: bool = True,
        post_save_callback: Optional[callable] = None,
    ):
        self.save_to_db = save_to_db
        self.save_to_files = save_to_files
        self.post_save_callback = post_save_callback

    @staticmethod
    def _normalize_bulk_export_run(run_dict: Dict) -> Dict:
        """
        Normalize bulk export run format to match Client API format.

        Bulk export format differs from Client API:
        - Uses 'id' instead of 'run_id'
        - Stores metadata in 'extra.metadata' instead of top-level 'metadata'
        - Some fields may be None instead of empty dicts
        - Datetime fields may contain pandas NaT values

        This method ensures all runs have the expected format for downstream processing.
        """
        # Map 'id' to 'run_id' (bulk export uses 'id', Client API uses 'run_id')
        if "id" in run_dict and "run_id" not in run_dict:
            run_dict["run_id"] = run_dict["id"]

        # Extract metadata from extra.metadata if not at top level
        if "extra" in run_dict and isinstance(run_dict["extra"], dict):
            extra_metadata = run_dict["extra"].get("metadata")
            if extra_metadata and not run_dict.get("metadata"):
                run_dict["metadata"] = extra_metadata

        # Ensure metadata is always a dict, never None (matches Client API behavior)
        if run_dict.get("metadata") is None:
            run_dict["metadata"] = {}

        # Ensure inputs and outputs are dicts (matches Client API defaults)
        if run_dict.get("inputs") is None:
            run_dict["inputs"] = {}
        if run_dict.get("outputs") is None:
            run_dict["outputs"] = {}

        # Convert pandas NaT to None for datetime fields
        # NaT gets converted to string 'NaT' which PostgreSQL rejects
        datetime_fields = [
            "start_time",
            "end_time",
            "completion_start_time",
            "completion_end_time",
        ]
        for field in datetime_fields:
            if field in run_dict:
                value = run_dict[field]
                # Check if value is NaT (can be pd.NaT object or string 'NaT')
                if pd.isna(value) or (isinstance(value, str) and value == "NaT"):
                    run_dict[field] = None

        return run_dict

    def process_s3_export(
        self,
        s3_path: str,
        endpoint_url: Optional[str] = None,
        error_threshold: float = 80.0,
        limit: Optional[int] = None,
        max_workers: int = 10,
    ) -> Dict[str, List[Dict]]:
        """Process Parquet files from S3.

        Args:
            s3_path: S3/GCS path to export (e.g., 's3://bucket/prefix' or 'gs://bucket/prefix')
            endpoint_url: Optional S3-compatible endpoint URL
            error_threshold: Error percentage threshold for filtering threads
            limit: Optional limit on number of threads to process
            max_workers: Maximum number of parallel workers (default: 50)
        """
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
        if s3_path.startswith("gs://") and not endpoint_url:
            # Use GCS filesystem for Google Cloud Storage (only if no endpoint_url)
            try:
                fs_s3 = fs.GcsFileSystem()
                print("DEBUG: GCS filesystem initialized")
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
        elif s3_path.startswith("gs://") and endpoint_url:
            # Use S3-compatible mode for GCS when endpoint_url is provided
            # This is used on Modal where we have HMAC keys instead of OAuth2
            print("DEBUG: Using S3-compatible mode for GCS with HMAC keys")
            fs_s3 = fs.S3FileSystem(
                endpoint_override=endpoint_url,
                access_key=os.getenv("GOOGLE_ACCESS_KEY_ID")
                or os.getenv("GCP_ACCESS_KEY")
                or os.getenv("GCS_ACCESS_KEY_ID")
                or os.getenv("AWS_ACCESS_KEY_ID"),
                secret_key=os.getenv("GOOGLE_ACCESS_KEY_SECRET")
                or os.getenv("GCP_ACCESS_SECRET_KEY")
                or os.getenv("GCS_SECRET_ACCESS_KEY")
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
        print("DEBUG: Finding all Parquet files")
        print(f"DEBUG: Bucket: {bucket}")
        print(f"DEBUG: Prefix: {prefix}")
        file_info = fs_s3.get_file_info(
            fs.FileSelector(f"{bucket}/{prefix}", recursive=True)
        )
        parquet_files = [
            f.path
            for f in file_info
            if f.path.endswith(".parquet") and f.type == fs.FileType.File
        ]

        print(f"📁 Found {len(parquet_files)} Parquet files to process")

        return self._process_parquet_files(
            parquet_files, fs_s3, error_threshold, limit, max_workers
        )

    def process_local_export(
        self,
        local_path: str,
        error_threshold: float = 80.0,
        limit: Optional[int] = None,
        max_workers: int = 50,
    ) -> Dict[str, List[Dict]]:
        """Process Parquet files from local directory.

        Args:
            local_path: Local directory path containing Parquet files
            error_threshold: Error percentage threshold for filtering threads
            limit: Optional limit on number of threads to process
            max_workers: Maximum number of parallel workers (default: 50)
        """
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
            parquet_files, fs_local, error_threshold, limit, max_workers
        )

    def _process_single_file(
        self,
        file_path: str,
        filesystem: Any,
        error_threshold: float,
        file_num: int,
        total_files: int,
    ) -> Dict[str, List[Dict]]:
        """Process a single Parquet file and return threads."""
        print(
            f"\n📄 Processing file {file_num}/{total_files}: {os.path.basename(file_path)}"
        )

        # Read Parquet file using ParquetFile to handle dictionary-encoded columns
        parquet_file = pq.ParquetFile(file_path, filesystem=filesystem)
        table = parquet_file.read()

        # Decode dictionary-encoded columns to plain strings to avoid type conflicts
        for col_idx, field in enumerate(table.schema):
            if pa.types.is_dictionary(field.type):
                col = table.column(col_idx)
                decoded_col = col.dictionary_decode()
                table = table.set_column(col_idx, field.name, decoded_col)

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

            # Normalize to match Client API format
            run_dict = self._normalize_bulk_export_run(run_dict)
            runs.append(run_dict)

        # Process runs into threads
        threads = process_batch_to_threads(runs, error_threshold)
        print(f"   Threads found: {len(threads)}")

        return threads

    def _process_parquet_files(
        self,
        parquet_files: List[str],
        filesystem: Any,
        error_threshold: float,
        limit: Optional[int],
        max_workers: int = 50,
    ) -> Dict[str, List[Dict]]:
        """Process Parquet files in parallel and save incrementally.

        Args:
            parquet_files: List of Parquet file paths to process
            filesystem: PyArrow filesystem instance
            error_threshold: Error percentage threshold for filtering
            limit: Optional limit on number of threads to process
            max_workers: Maximum number of parallel workers (default: 50)
        """
        all_threads = {}
        total_files = len(parquet_files)

        # Process files in parallel
        workers = min(max_workers, len(parquet_files))
        print(
            f"\n🚀 Processing {total_files} files with {workers} workers (max: {max_workers})..."
        )

        with ThreadPoolExecutor(max_workers=workers) as executor:
            # Submit all file processing tasks
            future_to_file = {
                executor.submit(
                    self._process_single_file,
                    file_path,
                    filesystem,
                    error_threshold,
                    i + 1,
                    total_files,
                ): file_path
                for i, file_path in enumerate(parquet_files)
            }

            # Process results as they complete
            for future in as_completed(future_to_file):
                file_path = future_to_file[future]
                try:
                    threads = future.result()

                    # Merge threads
                    for trace_id, thread_runs in threads.items():
                        if trace_id not in all_threads:
                            all_threads[trace_id] = []
                        all_threads[trace_id].extend(thread_runs)

                    # Save to database incrementally if enabled
                    print(
                        f"   DEBUG: save_to_db={self.save_to_db}, threads_count={len(threads)}, file={os.path.basename(file_path)}"
                    )
                    if self.save_to_db and threads:
                        print(f"   💾 Saving {len(threads)} threads from this file...")
                        save_threads_to_database(threads)

                        # Call post-save callback for linking or other operations
                        if self.post_save_callback:
                            try:
                                self.post_save_callback(threads)
                            except Exception as e:
                                print(f"   ⚠️  Post-save callback failed: {e}")
                    else:
                        print(
                            f"   ⚠️  SKIPPING SAVE: save_to_db={self.save_to_db}, has_threads={bool(threads)}"
                        )

                    print(
                        f"   ✅ File complete. Total threads so far: {len(all_threads)}"
                    )

                    # Check if we've reached the limit
                    if limit and len(all_threads) >= limit:
                        print(
                            f"\n🎯 Reached limit of {limit} threads - canceling remaining files"
                        )
                        # Cancel pending futures
                        for f in future_to_file:
                            f.cancel()
                        # Trim to exact limit
                        all_threads = dict(list(all_threads.items())[:limit])
                        break

                except Exception as e:
                    print(f"   ❌ Error processing {os.path.basename(file_path)}: {e}")

        print("\n📊 Processing complete:")
        print(f"   Total threads extracted: {len(all_threads)}")

        # Note: Database saving now happens incrementally, not at the end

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

    processor = LangsmithBulkExportToOcean(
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
