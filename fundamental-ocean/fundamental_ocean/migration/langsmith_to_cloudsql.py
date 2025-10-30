#!/usr/bin/env python3
"""
LangSmith to CloudSQL migration utility.

Exports LangSmith traces using the Bulk Export API and imports them into CloudSQL.
Can be used standalone or as part of a scheduled cron job.

uv run python fundamental-ocean/fundamental_ocean/migration/langsmith_to_cloudsql.py --hours 1
"""

import argparse
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.migration.langsmith_export.langsmith_bulk_export import (
    LangSmithBulkExporter,
)
from fundamental_ocean.migration.langsmith_export.process_bulk_export import (
    LangsmithBulkExportToOcean,
)
from fundamental_ocean.migration.utils import (
    find_agent_trace_by_client_id,
)
from fundamental_ocean.models import BaseExecution

# Constants
GCS_ENDPOINT = "https://storage.googleapis.com"


def construct_client_id(
    benchmark_run_id: str,
    task_id: str,
    trial_number: int,
    run_id: Optional[str],
) -> str:
    """Construct client ID based on benchmark type."""
    if "longcut" in benchmark_run_id:
        return run_id
    return f"{benchmark_run_id}:{task_id}_run_{trial_number}"


class LangSmithExportJob:
    """Manages the LangSmith bulk export workflow."""

    def __init__(
        self,
        bucket: str,
        prefix: str,
        project: str,
        error_threshold: float = 80.0,
        save_to_db: bool = True,
    ):
        self.bucket = bucket
        self.prefix = prefix
        self.project = project
        self.error_threshold = error_threshold
        self.save_to_db = save_to_db
        self.exporter = LangSmithBulkExporter(project=project)
        self.access_key, self.secret_key = self._load_gcs_credentials()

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

    def setup_gcs_destination(self) -> str:
        """Set up GCS destination. Reuses existing destination if found."""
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
        hours: int = 1,
        start_time: datetime = None,
        end_time: datetime = None,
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
        total_rows, total_files, _ = self.exporter.get_export_stats(export_id)

        return export_id, start_time, end_time, total_rows, total_files

    def process_parquet_files(self, export_id: str):
        """Process exported Parquet files and save to database."""
        gcs_path = f"gs://{self.bucket}/{self.prefix}/export_id={export_id}/"
        print(f"📁 Processing files from: {gcs_path}")

        processor = LangsmithBulkExportToOcean(
            save_to_db=self.save_to_db, save_to_files=False
        )
        threads = processor.process_s3_export(
            s3_path=gcs_path,
            endpoint_url=GCS_ENDPOINT,
            error_threshold=self.error_threshold,
            limit=None,
        )
        print(f"✅ Processed {len(threads)} threads")

    def cleanup_export_files(self, export_id: str):
        """Clean up exported Parquet files from GCS."""
        print("🗑️  Cleaning up exported files...")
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


def link_single_execution(execution: BaseExecution, ocean: Ocean) -> bool:
    """Link a single execution to its trace. Returns True if successful."""
    # Find and link the trace
    metadata = execution.metadata or {}
    client_id = construct_client_id(
        benchmark_run_id=execution.benchmark_run_id,
        task_id=execution.task_id,
        trial_number=metadata.get("trial_number"),
        run_id=metadata.get("run_id"),
    )
    if not client_id:
        print(f"   ⚠️  No client_id found for execution {execution.benchmark_run_id}")
        return False

    print(f"🔍 Finding trace for {client_id}")

    results = find_agent_trace_by_client_id(client_id)

    if results:
        # Take the first result (should only be one match)
        agent_trace_id, trace = results[0]
        ocean.executions.update(execution.id, agent_trace_id=agent_trace_id)
        return True
    else:
        print(
            f"   ⚠️  No agent trace found for client_id: {client_id} (execution: {execution.benchmark_run_id})"
        )
        return False


def link_traces_to_executions(start_time: datetime, end_time: datetime):
    """Link imported LangSmith traces to Ocean executions."""
    print("🔗 Linking traces to Ocean executions...")
    try:
        with Ocean() as ocean:
            executions = ocean.executions.query(
                started_after=start_time,
                started_before=end_time,
            )
            print(f"   Found {len(executions)} executions to process")

            linked, skipped, failed = 0, 0, 0
            for execution in executions:
                try:
                    if execution.agent_trace and execution.agent_trace.trace_id:
                        print(
                            f"   Execution {execution.benchmark_run_id} already has an agent trace"
                        )
                        skipped += 1
                        continue
                    result = link_single_execution(execution, ocean)
                    if result:
                        linked += 1
                        print(f"   ✅ Successfully linked {execution.benchmark_run_id}")
                    else:
                        failed += 1
                        print(f"   Failed to link {execution.benchmark_run_id}")
                except Exception as e:
                    print(f"   ⚠️  Error linking {execution.benchmark_run_id}: {e}")
                    failed += 1

            print(f"   ✅ Linked {linked} executions")
            if skipped > 0:
                print(f"   ⏭️  Skipped {skipped} already-linked")
            if failed > 0:
                print(f"   ⚠️  Failed to link {failed}")

    except Exception as e:
        print(f"   ⚠️  Trace linking failed (non-fatal): {e}")


def run_langsmith_export(
    hours: int = 48,
    bucket: str = "longcut-langsmith-exports",
    prefix: str = "hourly_exports",
    project: str = "longcut-staging",
    error_threshold: float = 80.0,
    save_to_db: bool = True,
    start_time: datetime = None,
    end_time: datetime = None,
) -> tuple[datetime, datetime]:
    """
    Main entry point for LangSmith export.

    Args:
        hours: Number of hours to look back from now (ignored if start_time/end_time provided)
        bucket: GCS bucket name
        prefix: Path prefix within bucket
        project: LangSmith project name
        error_threshold: Error percentage threshold for filtering
        save_to_db: Whether to save to database
        start_time: Optional specific start time (overrides hours)
        end_time: Optional specific end time (overrides hours)
    """
    if not hours and not start_time and not end_time:
        raise ValueError("Either hours or start_time and end_time must be provided")

    job = LangSmithExportJob(
        bucket=bucket,
        prefix=prefix,
        project=project,
        error_threshold=error_threshold,
        save_to_db=save_to_db,
    )

    destination_id = job.setup_gcs_destination()
    export_id, actual_start, actual_end, total_rows, total_files = (
        job.create_bulk_export(
            destination_id, hours=hours, start_time=start_time, end_time=end_time
        )
    )

    if total_files == 0:
        print(f"\n📭 No data exported. Skipping processing. (Rows: {total_rows})")
        return actual_start, actual_end

    job.process_parquet_files(export_id)
    job.cleanup_export_files(export_id)
    print("\n✅ Export completed successfully")

    if save_to_db:
        link_traces_to_executions(actual_start, actual_end)

    return actual_start, actual_end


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

    args = parser.parse_args()

    # run_langsmith_export(
    #     hours=args.hours,
    #     save_to_db=not args.no_save_to_db,
    # )
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(hours=1)
    if not args.no_save_to_db:
        link_traces_to_executions(start_time, end_time)
