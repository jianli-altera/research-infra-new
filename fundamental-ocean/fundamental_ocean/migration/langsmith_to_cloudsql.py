#!/usr/bin/env python3
"""
LangSmith to CloudSQL migration utility.

Exports LangSmith traces using the Bulk Export API and imports them into CloudSQL.
Processes, saves, and links traces incrementally for fault tolerance and efficiency.

Usage:
    uv run python fundamental-ocean/fundamental_ocean/migration/langsmith_to_cloudsql.py --hours 1
"""

import argparse
import os
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.migration.langsmith_export.langsmith_bulk_export import (
    LangSmithBulkExporter,
)
from fundamental_ocean.migration.langsmith_export.process_bulk_export import (
    LangsmithBulkExportToOcean,
)
from fundamental_ocean.migration.utils import find_agent_trace_by_client_id

# Constants
GCS_ENDPOINT = "https://storage.googleapis.com"


@dataclass
class LinkingTask:
    """Represents a single thread->execution linking task."""

    client_id: str
    trace_id: str
    benchmark_run_id: str
    task_id: str
    trial_number: int


def extract_client_id_from_thread(thread_runs: List[Dict]) -> Optional[str]:
    """
    Extract client_id from thread metadata.

    Format: "benchmark_run_id:task_id_run_trial_number"
    Example: "benchmark_20250101_abc:task_5_run_0"

    Args:
        thread_runs: List of run dictionaries in a thread

    Returns:
        Client ID string or None if required metadata is missing
    """
    if not thread_runs:
        return None

    metadata = thread_runs[0].get("metadata", {})
    return metadata.get("client_id")


def parse_linking_tasks(threads: Dict[str, List[Dict]]) -> List[LinkingTask]:
    """
    Parse threads into structured linking tasks.

    Args:
        threads: Dictionary mapping trace_id to list of run dictionaries

    Returns:
        List of LinkingTask objects with parsed metadata
    """
    tasks = []

    for trace_id, thread_runs in threads.items():
        client_id = extract_client_id_from_thread(thread_runs)
        if not client_id:
            print(f"   ⚠️  No client_id found for trace_id: {trace_id}")
            continue

        # Parse client_id: "benchmark_run_id:task_id_run_trial_number"
        print(f"   🔍 Parsing client_id: {client_id}")
        try:
            parts = client_id.split(":")
            if len(parts) != 2:
                continue

            benchmark_run_id = parts[0]
            task_and_trial = parts[1]

            if "_run_" not in task_and_trial:
                continue

            task_id, trial_str = task_and_trial.rsplit("_run_", 1)
            trial_number = int(trial_str)

            tasks.append(
                LinkingTask(
                    client_id=client_id,
                    trace_id=trace_id,
                    benchmark_run_id=benchmark_run_id,
                    task_id=task_id,
                    trial_number=trial_number,
                )
            )
        except (ValueError, AttributeError) as e:
            print(f"   ⚠️  Invalid client_id format '{client_id}': {e}")

    return tasks


def link_threads_to_executions(
    threads: Dict[str, List[Dict]], ocean: Ocean
) -> Tuple[int, int]:
    """
    Link threads to executions using efficient batched queries.

    Process:
    1. Parse threads into LinkingTask objects (client_id, benchmark, task, trial)
    2. Group tasks by (benchmark_run_id, task_id) for batching
    3. For each group, query executions once and build trial->execution map
    4. Link each task by finding agent_trace_ids and updating execution

    Args:
        threads: Dictionary mapping trace_id to list of run dictionaries
        ocean: Ocean instance for database operations

    Returns:
        Tuple of (successfully_linked_count, failed_count)
    """
    # Parse all threads into structured tasks
    print(f"   🔍 Checking {len(threads)} threads for linking metadata...")
    tasks = parse_linking_tasks(threads)
    if not tasks:
        print(
            "   ⏭️  No linkable threads found (missing benchmark_run_id/task_id/trial_number metadata)"
        )
        return 0, 0

    print(f"   📋 Found {len(tasks)} linkable tasks")

    # Group tasks by (benchmark_run_id, task_id) for efficient querying
    grouped_tasks = defaultdict(list)
    for task in tasks:
        key = (task.benchmark_run_id, task.task_id)
        grouped_tasks[key].append(task)

    linked_count = 0
    failed_count = 0

    # Process each batch of tasks with same benchmark_run_id and task_id
    for (benchmark_run_id, task_id), batch in grouped_tasks.items():
        try:
            # Single query for all executions in this benchmark/task
            executions = ocean.executions.query(
                benchmark_run_id=benchmark_run_id, task_id=task_id
            )

            # Build lookup: trial_number -> execution
            trial_map = {}
            for execution in executions:
                metadata = execution.metadata or {}
                trial_num = metadata.get("trial_number")
                if trial_num is not None:
                    trial_map[trial_num] = execution

            # Link each task in the batch
            for task in batch:
                execution = trial_map.get(task.trial_number)
                if not execution:
                    print(
                        f"   ⚠️  No execution for {task.benchmark_run_id}:{task.task_id} trial {task.trial_number}"
                    )
                    failed_count += 1
                    continue

                # Skip if already linked
                if execution.agent_traces and all(
                    trace.message_history for trace in execution.agent_traces
                ):
                    linked_count += 1
                    print(
                        f"   ⏭️  Already linked: benchmark_run={task.benchmark_run_id}, "
                        f"task={task.task_id}, trial={task.trial_number}, "
                        f"execution_id={execution.id}"
                    )
                    continue

                # Find agent_trace(s) for this client_id
                results = find_agent_trace_by_client_id(task.client_id)
                if not results:
                    print(f"   ⚠️  No agent trace for client_id: {task.client_id}")
                    failed_count += 1
                    continue

                # Collect all agent trace IDs
                agent_trace_ids = [trace_id for trace_id, _ in results if trace_id]

                if not agent_trace_ids:
                    print(
                        f"   ⚠️  No valid agent trace IDs for client_id: {task.client_id}"
                    )
                    failed_count += 1
                    continue

                # Link execution to agent traces
                ocean.executions.update(execution.id, agent_trace_ids=agent_trace_ids)
                linked_count += 1
                print(
                    f"   🔗 Linked: benchmark_run={task.benchmark_run_id}, "
                    f"task={task.task_id}, trial={task.trial_number}, "
                    f"execution_id={execution.id}"
                )

        except Exception as e:
            print(f"   ❌ Batch linking failed for {benchmark_run_id}:{task_id}: {e}")
            failed_count += len(batch)

    return linked_count, failed_count


class LangSmithExportJob:
    """Orchestrates LangSmith bulk export, processing, and incremental linking."""

    def __init__(
        self,
        bucket: str,
        prefix: str,
        project: str,
        error_threshold: float = 80.0,
        save_to_db: bool = True,
        link_traces: bool = True,
    ):
        """
        Initialize export job.

        Args:
            bucket: GCS bucket name
            prefix: Path prefix within bucket
            project: LangSmith project name
            error_threshold: Error percentage threshold for filtering
            save_to_db: Whether to save to database
            link_traces: Whether to link traces to executions incrementally
        """
        self.bucket = bucket
        self.prefix = prefix
        self.project = project
        self.error_threshold = error_threshold
        self.save_to_db = save_to_db
        self.link_traces = link_traces
        self.exporter = LangSmithBulkExporter(project=project)
        self.access_key, self.secret_key = self._load_gcs_credentials()

        # Track linking statistics
        self.linked_count = 0
        self.failed_count = 0

    def _load_gcs_credentials(self) -> tuple[str, str]:
        """Load GCS credentials from environment variables."""
        access_key = os.getenv("GOOGLE_ACCESS_KEY_ID") or os.getenv("GCP_ACCESS_KEY")
        secret_key = os.getenv("GOOGLE_ACCESS_KEY_SECRET") or os.getenv(
            "GCP_ACCESS_SECRET_KEY"
        )
        if not access_key or not secret_key:
            raise ValueError(
                "Missing GCS credentials. Set GOOGLE_ACCESS_KEY_ID and "
                "GOOGLE_ACCESS_KEY_SECRET environment variables"
            )
        return access_key, secret_key

    def _link_threads_callback(self, threads: Dict[str, List[Dict]]):
        """
        Callback invoked after each Parquet file is saved.

        Args:
            threads: Dictionary mapping trace_id to list of run dictionaries
        """
        if not self.link_traces:
            return

        with Ocean() as ocean:
            linked, failed = link_threads_to_executions(threads, ocean)
            self.linked_count += linked
            self.failed_count += failed

    def setup_gcs_destination(self) -> str:
        """Set up GCS destination, reusing existing if found."""
        print("📤 Setting up GCS destination...")

        # Check for existing destination
        for dest in self.exporter.list_destinations():
            config = dest.get("config", {})
            if (
                config.get("bucket_name") == self.bucket
                and config.get("prefix") == self.prefix
            ):
                print(f"♻️  Using existing destination: {dest['id']}")
                return dest["id"]

        # Create new destination
        print(f"🆕 Creating new destination for bucket '{self.bucket}'...")
        return self.exporter.create_destination(
            {
                "destination_type": "s3",
                "display_name": f"Hourly Export - {self.bucket}",
                "config": {
                    "bucket_name": self.bucket,
                    "prefix": self.prefix,
                    "endpoint_url": GCS_ENDPOINT,
                },
                "credentials": {
                    "access_key_id": self.access_key,
                    "secret_access_key": self.secret_key,
                },
            }
        )

    def create_bulk_export(
        self,
        destination_id: str,
        hours: int,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> tuple[str, datetime, datetime, int, int]:
        """Create and wait for bulk export to complete."""
        if start_time is None or end_time is None:
            end_time = datetime.now(timezone.utc)
            start_time = end_time - timedelta(hours=hours)
        print(f"⏰ Time window: {start_time.isoformat()} to {end_time.isoformat()}")

        print("\n📦 Creating bulk export job...")
        export_id = self.exporter.create_export(
            destination_id=destination_id,
            start_time=start_time,
            end_time=end_time,
            filter_expression=None,
            wait_for_completion=True,
        )
        print(f"✅ Export completed: {export_id}")

        # Get export metadata
        total_rows, total_files = 0, 0
        for run in self.exporter.list_export_runs(export_id):
            result = run.get("metadata", {}).get("result", {})
            if result:
                total_rows += result.get("rows_written", 0)
                total_files += len(result.get("exported_files", []))

        return export_id, start_time, end_time, total_rows, total_files

    def process_parquet_files(self, export_id: str):
        """Process Parquet files, save to database, and link incrementally."""
        gcs_path = f"gs://{self.bucket}/{self.prefix}/export_id={export_id}/"
        print(f"📁 Processing files from: {gcs_path}")

        processor = LangsmithBulkExportToOcean(
            save_to_db=self.save_to_db,
            save_to_files=False,
            post_save_callback=self._link_threads_callback
            if self.link_traces
            else None,
        )
        threads = processor.process_s3_export(
            s3_path=gcs_path,
            endpoint_url=GCS_ENDPOINT,
            error_threshold=self.error_threshold,
            limit=None,
        )
        print(f"✅ Processed {len(threads)} threads")

        # Print linking summary
        if self.link_traces:
            print("\n🔗 Linking Summary:")
            print(f"   ✅ Successfully linked: {self.linked_count}")
            if self.failed_count > 0:
                print(f"   ⚠️  Failed to link: {self.failed_count}")

    def cleanup_export_files(self, export_id: str):
        """Clean up exported Parquet files from GCS."""
        print("\n🗑️  Cleaning up exported files...")
        try:
            import boto3

            s3_client = boto3.client(
                "s3",
                endpoint_url=GCS_ENDPOINT,
                aws_access_key_id=self.access_key,
                aws_secret_access_key=self.secret_key,
            )
            export_prefix = f"{self.prefix}/export_id={export_id}/"

            # List all objects to delete
            objects_to_delete = []
            paginator = s3_client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket, Prefix=export_prefix):
                if "Contents" in page:
                    objects_to_delete.extend(
                        [{"Key": obj["Key"]} for obj in page["Contents"]]
                    )

            if not objects_to_delete:
                print("   ℹ️  No files found to delete")
                return

            # Delete files individually (GCS doesn't support batch delete)
            deleted_count = 0
            for obj in objects_to_delete:
                try:
                    s3_client.delete_object(Bucket=self.bucket, Key=obj["Key"])
                    deleted_count += 1
                except Exception as e:
                    print(f"   ⚠️  Failed to delete {obj['Key']}: {e}")

            print(f"   ✅ Deleted {deleted_count}/{len(objects_to_delete)} files")

        except Exception as e:
            print(f"   ⚠️  Cleanup failed (lifecycle policy will handle it): {e}")

    def run(
        self,
        hours: int,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> tuple[datetime, datetime]:
        """Execute the complete export workflow."""
        destination_id = self.setup_gcs_destination()
        export_id, actual_start, actual_end, total_rows, total_files = (
            self.create_bulk_export(
                destination_id, hours, start_time=start_time, end_time=end_time
            )
        )

        if total_files == 0:
            print(f"\n📭 No data exported. Skipping processing. (Rows: {total_rows})")
            return actual_start, actual_end

        self.process_parquet_files(export_id)
        self.cleanup_export_files(export_id)

        print("\n✅ Export workflow completed successfully")
        return actual_start, actual_end


def run_langsmith_export(
    hours: int = 48,
    bucket: str = "longcut-langsmith-exports",
    prefix: str = "hourly_exports",
    project: str = "longcut-staging",
    error_threshold: float = 80.0,
    save_to_db: bool = True,
    link_traces: bool = True,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
) -> tuple[datetime, datetime]:
    """
    Main entry point for LangSmith export workflow.

    Args:
        hours: Number of hours to look back from now (ignored if start_time/end_time provided)
        bucket: GCS bucket name
        prefix: Path prefix within bucket
        project: LangSmith project name
        error_threshold: Error percentage threshold for filtering
        save_to_db: Whether to save to database
        link_traces: Whether to link traces to executions incrementally
        start_time: Optional specific start time (overrides hours)
        end_time: Optional specific end time (overrides hours)

    Returns:
        Tuple of (actual_start_time, actual_end_time)
    """
    if not hours and not start_time and not end_time:
        raise ValueError("Either hours or start_time and end_time must be provided")

    job = LangSmithExportJob(
        bucket=bucket,
        prefix=prefix,
        project=project,
        error_threshold=error_threshold,
        save_to_db=save_to_db,
        link_traces=link_traces,
    )
    return job.run(hours=hours, start_time=start_time, end_time=end_time)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Export LangSmith traces to CloudSQL via bulk export"
    )
    parser.add_argument(
        "--hours",
        type=int,
        default=1,
        help="Number of hours to look back from now (default: 1)",
    )
    parser.add_argument(
        "--no-save-to-db",
        action="store_true",
        help="Skip saving to database (default: saves to DB)",
    )
    parser.add_argument(
        "--no-link-traces",
        action="store_true",
        help="Skip linking traces to executions (default: links traces)",
    )

    args = parser.parse_args()
    run_langsmith_export(
        hours=args.hours,
        save_to_db=not args.no_save_to_db,
        link_traces=not args.no_link_traces,
    )
