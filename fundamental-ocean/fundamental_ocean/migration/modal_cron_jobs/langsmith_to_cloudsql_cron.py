#!/usr/bin/env python3
"""
3-Stage Non-Blocking LangSmith Export Pipeline

This replaces the old monolithic cron job with a decoupled, fault-tolerant pipeline:

Stage 1 - Export Creator (hourly):
    - Creates LangSmith bulk export jobs (non-blocking)
    - Returns immediately without waiting for completion
    - Idempotent: reuses existing exports for same time window

Stage 2 - Export Poller (every 10 minutes):
    - Queries LangSmith API for completed exports
    - Filters out already-processed exports (via processed_exports table)
    - Spawns processor jobs for newly completed exports

Stage 3 - Processor (spawned async):
    - Downloads Parquet files from GCS
    - Processes threads (existing logic preserved)
    - Saves to database (existing logic preserved)
    - Links to executions incrementally (existing logic preserved)
    - Marks export as processed
    - Cleans up GCS files

Key benefits:
- Non-blocking: Export creation returns in <5 seconds
- Stateless: LangSmith API is source of truth
- Idempotent: Safe to retry any operation
- Fault-tolerant: Failed processing can be retried independently
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Dict, List

import modal

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.migration.export_orchestrator import ExportOrchestrator
from fundamental_ocean.migration.langsmith_export.process_bulk_export import (
    LangsmithBulkExportToOcean,
)
from fundamental_ocean.migration.langsmith_to_cloudsql import (
    link_threads_to_executions,
)
from fundamental_ocean.migration.modal_cron_jobs.modal_app import app
from fundamental_ocean.modal_utils.app_names import create_env_secret
from fundamental_ocean.utils.modal_utils import (
    GCS_SECRET,
    LANGSMITH_SECRET,
    trace_volume,
)

# ============================================================================
# STAGE 1: Export Creator (Non-Blocking)
# ============================================================================


@app.function(
    schedule=modal.Cron("0 * * * *"),  # Every hour
    timeout=300,  # 5 minutes (fast!)
    secrets=create_env_secret(LANGSMITH_SECRET, GCS_SECRET),
)
def create_export_longcut_benchmark(
    hours: int = 5,
    start_time: datetime = None,
    end_time: datetime = None,
    bucket: str = "longcut-langsmith-exports",
    prefix: str = "hourly_exports",
):
    """
    Create LangSmith export for longcut-benchmark (non-blocking).

    This runs every hour and creates an export job for the past 5 hours.
    Returns immediately without waiting for the export to complete.
    The export poller will detect completion and spawn processing.

    Args:
        hours: Hours to look back from now (ignored if start_time/end_time provided)
        start_time: Optional explicit start time (for backfill)
        end_time: Optional explicit end time (for backfill)
        bucket: GCS bucket name
        prefix: GCS prefix for exports
    """
    project = "longcut-benchmark"
    print(f"🚀 [Export Creator] Starting for {project}")

    # Calculate time window
    if start_time and end_time:
        print("   Using explicit time range from backfill")
    else:
        print(f"   Lookback window: {hours} hours")
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(hours=hours)

    print(f"   Time range: {start_time.isoformat()} to {end_time.isoformat()}")

    # Create or reuse export (idempotent, non-blocking)
    orchestrator = ExportOrchestrator(project, bucket, prefix)
    export_id, status = orchestrator.create_export_if_needed(start_time, end_time)

    print(f"✅ [Export Creator] Export created: {export_id}")
    print(f"   Status: {status}")
    print("   Processing will start when export completes (check poller)")

    return {"export_id": export_id, "status": status, "project": project}


@app.function(
    schedule=modal.Cron("0 * * * *"),  # Every hour
    timeout=300,  # 5 minutes (fast!)
    secrets=create_env_secret(LANGSMITH_SECRET, GCS_SECRET),
)
def create_export_longcut_staging(
    hours: int = 5,
    start_time: datetime = None,
    end_time: datetime = None,
    bucket: str = "longcut-langsmith-exports",
    prefix: str = "hourly_exports",
):
    """
    Create LangSmith export for longcut-staging (non-blocking).

    Same as benchmark version but for staging project.

    Args:
        hours: Hours to look back from now (ignored if start_time/end_time provided)
        start_time: Optional explicit start time (for backfill)
        end_time: Optional explicit end time (for backfill)
        bucket: GCS bucket name
        prefix: GCS prefix for exports
    """
    project = "longcut-staging"
    print(f"🚀 [Export Creator] Starting for {project}")

    # Calculate time window
    if start_time and end_time:
        print("   Using explicit time range from backfill")
    else:
        print(f"   Lookback window: {hours} hours")
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(hours=hours)

    print(f"   Time range: {start_time.isoformat()} to {end_time.isoformat()}")

    # Create or reuse export (idempotent, non-blocking)
    orchestrator = ExportOrchestrator(project, bucket, prefix)
    export_id, status = orchestrator.create_export_if_needed(start_time, end_time)

    print(f"✅ [Export Creator] Export created: {export_id}")
    print(f"   Status: {status}")
    print("   Processing will start when export completes (check poller)")

    return {"export_id": export_id, "status": status, "project": project}


# ============================================================================
# STAGE 2: Export Poller (Stateless)
# ============================================================================


@app.function(
    schedule=modal.Cron("*/10 * * * *"),  # Every 10 minutes
    timeout=300,  # 5 minutes
    secrets=create_env_secret(LANGSMITH_SECRET, GCS_SECRET),
)
def poll_and_spawn_processors(
    bucket: str = "longcut-langsmith-exports",
    prefix: str = "hourly_exports",
):
    """
    Poll for completed exports and spawn processors.

    This runs every 10 minutes and:
    1. Queries LangSmith API for completed exports
    2. Filters out already-processed exports (via DB)
    3. Spawns processor jobs for newly completed exports

    Stateless: No local state, everything queried from LangSmith API + DB.
    """
    print("🔍 [Export Poller] Starting poll cycle")

    # Poll both projects
    projects = ["longcut-benchmark", "longcut-staging"]
    total_spawned = 0

    for project in projects:
        print(f"\n📊 Polling {project}...")

        orchestrator = ExportOrchestrator(project, bucket, prefix)
        unprocessed_exports = orchestrator.get_completed_unprocessed_exports()

        if not unprocessed_exports:
            print(f"   ✅ No unprocessed exports for {project}")
            continue

        print(f"   📦 Found {len(unprocessed_exports)} exports to process")

        # Spawn processor for each export
        for export in unprocessed_exports:
            export_id = export["export_id"]
            
            print(f"   🚀 Spawning processor for {export_id}")

            # Spawn async processor (doesn't wait)
            process_export.spawn(
                export_id=export_id,
                project=project,
                bucket=bucket,
                prefix=prefix,
            )
            total_spawned += 1

    print(f"\n✅ [Export Poller] Spawned {total_spawned} processors")

    return {"spawned_count": total_spawned}


# ============================================================================
# STAGE 3: Processor (Unified Processing + Linking)
# ============================================================================


@app.function(
    timeout=7200,  # 2 hours
    secrets=create_env_secret(LANGSMITH_SECRET, GCS_SECRET),
    volumes={"/data": trace_volume},
    retries=modal.Retries(max_retries=3, backoff_coefficient=2.0),
)
def process_export(
    export_id: str,
    project: str,
    bucket: str = "longcut-langsmith-exports",
    prefix: str = "hourly_exports",
    error_threshold: float = 80.0,
):
    """
    Process completed export (Parquet files → database → link traces).

    This function wraps all existing processing and linking logic:
    1. Get export metadata from LangSmith API
    2. Mark export as processing + fail if already processing, atomically
    3. Process Parquet files (existing LangsmithBulkExportToOcean)
    4. Link traces incrementally (existing link_threads_to_executions)
    5. Mark export as processed in DB
    6. Cleanup GCS files

    Preserves all existing processing and linking logic - just adds orchestration.

    Args:
        export_id: UUID of the completed export
        project: LangSmith project name
        bucket: GCS bucket name
        prefix: GCS prefix
        error_threshold: Error percentage threshold for filtering
    """
    print(f"🚀 [Processor] Starting for export {export_id}")
    print(f"   Project: {project}")

    # Get export metadata
    orchestrator = ExportOrchestrator(project, bucket, prefix)
    try:
        metadata = orchestrator.get_export_metadata(export_id)
    except Exception as e:
        print(f"❌ Failed to get export metadata: {e}")
        raise

    print(f"   Status: {metadata['status']}")
    print(f"   Time range: {metadata['start_time']} to {metadata['end_time']}")
    print(f"   GCS path: {metadata['gcs_path']}")
    print(f"   Files: {metadata['file_count']}, Rows: {metadata['row_count']}")

    # Determine whether processing is necessary
    if metadata["status"] != "Completed":
        print(f"⚠️  Export not completed (status: {metadata['status']}). Skipping.")
        return
    if metadata["file_count"] == 0:
        print("📭 No files to process. Marking as completed.")
        orchestrator.mark_as_processed(
            export_id=export_id,
            start_time=metadata["start_time"],
            end_time=metadata["end_time"],
            file_count=0,
            thread_count=0,
            status="completed",
        )
        return

    # Mark export as processing + fail if already processing, atomically
    processing = orchestrator.mark_export_processing(
        export_id, 
        metadata["start_time"], 
        metadata["end_time"], 
        metadata["file_count"]
    )
    if not processing:
        print(f"   ⏭️  Skipping {export_id} (already claimed by another poller)")
        return
    print(f"   ✅ Marked {export_id} as processing")

    # Track linking statistics
    linked_count = 0
    failed_count = 0
    thread_count = 0

    # Linking callback (called after each Parquet file)
    def link_threads_callback(threads: Dict[str, List[Dict]]):
        """Link threads to executions incrementally."""
        nonlocal linked_count, failed_count

        print(f"   🔗 Linking callback invoked with {len(threads)} threads")
        with Ocean() as ocean:
            linked, failed = link_threads_to_executions(threads, ocean)
            linked_count += linked
            failed_count += failed
            print(f"   📊 Linking result: {linked} linked, {failed} failed")

    # Process Parquet files (PRESERVE EXISTING LOGIC)
    # Wrap in try-except to ensure we ALWAYS mark final status
    processing_status = "failed"  # Default to failed, update to completed on success
    try:
        print(f"\n📁 Processing Parquet files from {metadata['gcs_path']}")

        processor = LangsmithBulkExportToOcean(
            save_to_db=True,
            save_to_files=False,
            post_save_callback=link_threads_callback,  # Incremental linking
        )

        gcs_endpoint = "https://storage.googleapis.com"
        threads = processor.process_s3_export(
            s3_path=metadata["gcs_path"],
            endpoint_url=gcs_endpoint,
            error_threshold=error_threshold,
            limit=None,
            max_workers=10,  # Limit to prevent database connection pool exhaustion
        )

        thread_count = len(threads)
        print(f"✅ Processed {thread_count} threads")

        # Print linking summary
        print("\n🔗 Linking Summary:")
        print(f"   ✅ Successfully linked: {linked_count}")
        if failed_count > 0:
            print(f"   ⚠️  Failed to link: {failed_count}")

        # Cleanup GCS files on success
        _cleanup_export_files(export_id, bucket, prefix)

        # Mark as completed only if we got here without exception
        processing_status = "completed"

    except Exception as e:
        print(f"\n❌ [Processor] Failed to process export {export_id}: {e}")
        print("   Marking as failed to prevent infinite retries")
        processing_status = "failed"
        # thread_count remains 0 from initialization

    finally:
        # ALWAYS mark final status (completed or failed)
        # This prevents the poller from spawning infinite retries
        orchestrator.mark_as_processed(
            export_id=export_id,
            start_time=metadata["start_time"],
            end_time=metadata["end_time"],
            file_count=metadata["file_count"],
            thread_count=thread_count,
            status=processing_status,
        )

    print(
        f"\n✅ [Processor] Finished export {export_id} with status: {processing_status}"
    )


def _cleanup_export_files(export_id: str, bucket: str, prefix: str):
    """Clean up exported Parquet files from GCS."""
    print("\n🗑️  Cleaning up exported files...")

    try:
        import boto3

        gcs_endpoint = "https://storage.googleapis.com"
        access_key = os.getenv("GOOGLE_ACCESS_KEY_ID") or os.getenv("GCP_ACCESS_KEY")
        secret_key = os.getenv("GOOGLE_ACCESS_KEY_SECRET") or os.getenv(
            "GCP_ACCESS_SECRET_KEY"
        )

        if not access_key or not secret_key:
            print("   ⚠️  Missing GCS credentials, skipping cleanup")
            return

        s3_client = boto3.client(
            "s3",
            endpoint_url=gcs_endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
        )

        export_prefix = f"{prefix}/export_id={export_id}/"

        # List all objects to delete
        objects_to_delete = []
        paginator = s3_client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket, Prefix=export_prefix):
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
                s3_client.delete_object(Bucket=bucket, Key=obj["Key"])
                deleted_count += 1
            except Exception as e:
                print(f"   ⚠️  Failed to delete {obj['Key']}: {e}")

        print(f"   ✅ Deleted {deleted_count}/{len(objects_to_delete)} files")

    except Exception as e:
        print(f"   ⚠️  Cleanup failed (lifecycle policy will handle it): {e}")
