#!/usr/bin/env python3
"""
Export orchestrator for LangSmith bulk exports.

Manages export lifecycle using LangSmith API as source of truth:
- Creates exports non-blocking (doesn't wait for completion)
- Finds completed exports ready to process
- Tracks processed exports to avoid duplicates
- Enables idempotent backfills and fault-tolerant processing

Architecture:
    LangSmith API (source of truth)
         ↓
    ExportOrchestrator (stateless coordination)
         ↓
    processed_exports table (minimal tracking)
"""

import os
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from fundamental_ocean.config import _build_connection_string
from fundamental_ocean.db.database import Database
from fundamental_ocean.migration.langsmith_export.langsmith_bulk_export import (
    LangSmithBulkExporter,
)


class ExportOrchestrator:
    """Manages LangSmith bulk exports using LangSmith API as source of truth.

    This class provides stateless coordination between LangSmith's bulk export API
    and our processing pipeline. It never waits for exports to complete, instead
    relying on the poller to detect completion and spawn processing jobs.

    Example:
        # Create export (non-blocking)
        orchestrator = ExportOrchestrator("longcut-benchmark", "bucket", "prefix")
        export_id = orchestrator.create_export_if_needed(start_time, end_time)

        # Later, poller finds completed exports
        exports = orchestrator.get_completed_unprocessed_exports()
        for export in exports:
            # Spawn processing job
            process_export(export['export_id'])
    """

    def __init__(
        self,
        project: str,
        bucket: str,
        prefix: str,
        db_connection_string: Optional[str] = None,
    ):
        """Initialize orchestrator.

        Args:
            project: LangSmith project name ("longcut-benchmark" or "longcut-staging")
            bucket: GCS bucket name for exports
            prefix: GCS prefix for exports
            db_connection_string: Optional database connection string (defaults to Ocean config)
        """
        self.project = project
        self.bucket = bucket
        self.prefix = prefix

        # LangSmith API client
        self.exporter = LangSmithBulkExporter(project=project)

        # Database connection (use Ocean config by default)
        self.db_connection_string = db_connection_string or _build_connection_string()

        # Setup destination (idempotent - reuses if exists)
        self.destination_id = self._setup_destination()

    def _setup_destination(self) -> str:
        """Setup GCS destination for exports (idempotent).

        Checks for existing destination matching bucket+prefix, creates if not found.

        Returns:
            destination_id: UUID of the destination
        """
        # Check for existing destination
        destinations = self.exporter.list_destinations()
        for dest in destinations:
            config = dest.get("config", {})
            if (
                config.get("bucket_name") == self.bucket
                and config.get("prefix") == self.prefix
            ):
                print(f"♻️  Reusing existing destination: {dest['id']}")
                return dest["id"]

        # Create new destination
        print(f"🆕 Creating new destination: {self.bucket}/{self.prefix}")

        # Get GCS credentials
        access_key = os.getenv("GCP_ACCESS_KEY")
        secret_key = os.getenv("GCP_ACCESS_SECRET_KEY")
        if not access_key or not secret_key:
            raise ValueError(
                "GCP_ACCESS_KEY and GCP_ACCESS_SECRET_KEY must be set for export destination"
            )

        destination_config = {
            "destination_type": "s3",
            "display_name": f"LangSmith Export - {self.bucket}/{self.prefix}",
            "config": {
                "bucket_name": self.bucket,
                "prefix": self.prefix,
                "endpoint_url": "https://storage.googleapis.com",
            },
            "credentials": {
                "access_key_id": access_key,
                "secret_access_key": secret_key,
            },
        }

        return self.exporter.create_destination(destination_config)

    def create_export_if_needed(
        self,
        start_time: datetime,
        end_time: datetime,
    ) -> Tuple[str, str]:
        """Create export or return existing one (idempotent, non-blocking).

        Checks LangSmith API for existing exports matching (project, start_time, end_time).
        If found and status is Pending/Completed, returns existing export_id.
        If not found, creates new export (wait_for_completion=False).

        Args:
            start_time: Start of time window (timezone-aware datetime)
            end_time: End of time window (timezone-aware datetime)

        Returns:
            Tuple of (export_id, status):
                - export_id: UUID string
                - status: "pending", "completed", "failed"

        Raises:
            ValueError: If times are not timezone-aware
        """
        # Validate timezone-aware
        if start_time.tzinfo is None or end_time.tzinfo is None:
            raise ValueError("start_time and end_time must be timezone-aware")

        # Normalize to UTC for comparison
        start_utc = start_time.astimezone(timezone.utc)
        end_utc = end_time.astimezone(timezone.utc)

        # Query LangSmith API for existing exports
        exports = self.exporter.list_exports()

        for export in exports:
            # Match by project (session_id), start_time, end_time
            if export.get("session_id") != self.exporter.project_id:
                continue

            # Parse export times
            try:
                export_start = datetime.fromisoformat(
                    export["start_time"].replace("Z", "+00:00")
                )
                export_end = datetime.fromisoformat(
                    export["end_time"].replace("Z", "+00:00")
                )
            except (KeyError, ValueError):
                continue

            # Compare times (allow small tolerance for floating point precision)
            time_tolerance_seconds = 1
            start_match = (
                abs((export_start - start_utc).total_seconds()) < time_tolerance_seconds
            )
            end_match = (
                abs((export_end - end_utc).total_seconds()) < time_tolerance_seconds
            )

            if start_match and end_match:
                status = export.get("status", "Unknown").lower()
                export_id = export["id"]

                if status in ["pending", "completed"]:
                    print(f"♻️  Found existing export: {export_id} (status: {status})")
                    return export_id, status
                elif status == "failed":
                    print(f"⚠️  Found failed export: {export_id} - creating new one")
                    # Continue to create new export
                    break

        # No matching export found - create new one
        print(f"🆕 Creating new export for {start_utc} to {end_utc}")
        export_id = self.exporter.create_export(
            destination_id=self.destination_id,
            start_time=start_utc,
            end_time=end_utc,
            wait_for_completion=False,  # Non-blocking!
        )

        return export_id, "pending"

    def get_completed_unprocessed_exports(self) -> List[Dict]:
        """Find exports ready to process.

        Queries LangSmith API for completed exports, then filters out
        those already in processed_exports table.

        Returns:
            List of export metadata dicts:
                {
                    "export_id": str,
                    "project": str,
                    "start_time": datetime,
                    "end_time": datetime,
                    "gcs_path": str,
                }
        """
        # Query LangSmith API for all exports
        exports = self.exporter.list_exports()

        # Filter by project and status
        completed_exports = []
        for export in exports:
            # Match project
            if export.get("session_id") != self.exporter.project_id:
                continue

            # Check status
            if export.get("status") != "Completed":
                continue

            completed_exports.append(export)

        if not completed_exports:
            return []

        # Query database for already processed/processing exports
        with Database(self.db_connection_string) as db:
            export_ids = [export["id"] for export in completed_exports]
            placeholders = ",".join(["%s"] * len(export_ids))
            query = f"""
                SELECT export_id, status
                FROM processed_exports
                WHERE export_id IN ({placeholders})
            """
            processed = db.execute(query, tuple(export_ids))
            # Exclude exports that are processing, completed, or failed
            processed_ids = {str(row["export_id"]) for row in processed}

        # Filter out processed exports
        unprocessed = []
        for export in completed_exports:
            export_id = export["id"]
            if export_id in processed_ids:
                continue

            # Parse times
            try:
                start_time = datetime.fromisoformat(
                    export["start_time"].replace("Z", "+00:00")
                )
                end_time = datetime.fromisoformat(
                    export["end_time"].replace("Z", "+00:00")
                )
            except (KeyError, ValueError) as e:
                print(f"⚠️  Skipping export {export_id}: invalid times - {e}")
                continue

            # Extract GCS path
            dest_config = export.get("destination_config", {})
            bucket = dest_config.get("bucket_name", self.bucket)
            prefix = dest_config.get("prefix", self.prefix)
            gcs_path = f"gs://{bucket}/{prefix}/export_id={export_id}"

            unprocessed.append(
                {
                    "export_id": export_id,
                    "project": self.project,
                    "start_time": start_time,
                    "end_time": end_time,
                    "gcs_path": gcs_path,
                }
            )

        print(
            f"📊 Found {len(unprocessed)} unprocessed exports (out of {len(completed_exports)} completed)"
        )
        return unprocessed

    def mark_export_processing(
        self, 
        export_id: str, 
        start_time: datetime, 
        end_time: datetime, 
        file_count: int
    ) -> bool:
        """Mark an export as processing to prevent duplicate processors.
        Args:
            export_id: UUID of the export
            start_time: Start of export time window
            end_time: End of export time window
            file_count: Number of Parquet files processed
        Returns:
            True if successfully marked as processing, False if already processing
        """
        with Database(self.db_connection_string) as db:
            query = """
                INSERT INTO processed_exports
                    (export_id, project, start_time, end_time, file_count, thread_count, status)
                VALUES (%s, %s, %s, %s, %s, 0, 'processing')
                ON CONFLICT (export_id) DO NOTHING
                RETURNING export_id
            """
            result = db.execute(query, (export_id, self.project, start_time, end_time, file_count))
            return len(result) > 0

    def mark_as_processed(
        self,
        export_id: str,
        start_time: datetime,
        end_time: datetime,
        file_count: int,
        thread_count: int,
        status: str = "completed",
    ):
        """Record export processing status in database. (completed or failed)

        Args:
            export_id: UUID of the export
            start_time: Start of export time window
            end_time: End of export time window
            file_count: Number of Parquet files processed
            thread_count: Number of threads extracted
            status: Processing status ('processing', 'completed', 'failed')
        """
        with Database(self.db_connection_string) as db:
            query = """
                INSERT INTO processed_exports
                    (export_id, project, start_time, end_time, file_count, thread_count, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (export_id) DO UPDATE SET
                    file_count = EXCLUDED.file_count,
                    thread_count = EXCLUDED.thread_count,
                    status = EXCLUDED.status,
                    processed_at = NOW()
            """
            db.execute(
                query,
                (
                    export_id,
                    self.project,
                    start_time,
                    end_time,
                    file_count,
                    thread_count,
                    status,
                ),
            )

        print(
            f"✅ Marked export {export_id} as {status} ({file_count} files, {thread_count} threads)"
        )

    def get_export_metadata(self, export_id: str) -> Dict:
        """Get export metadata from LangSmith API.

        Args:
            export_id: UUID of the export

        Returns:
            Export metadata dict with keys:
                - export_id: str
                - status: str
                - start_time: datetime
                - end_time: datetime
                - gcs_path: str
                - file_count: int
                - row_count: int
        """
        export = self.exporter.get_export_status(export_id)

        # Parse times
        start_time = datetime.fromisoformat(export["start_time"].replace("Z", "+00:00"))
        end_time = datetime.fromisoformat(export["end_time"].replace("Z", "+00:00"))

        # Extract GCS path
        dest_config = export.get("destination_config", {})
        bucket = dest_config.get("bucket_name", self.bucket)
        prefix = dest_config.get("prefix", self.prefix)
        gcs_path = f"gs://{bucket}/{prefix}/export_id={export_id}"

        # Get file count and row count
        runs = self.exporter.list_export_runs(export_id)
        file_count = 0
        row_count = 0
        for run in runs:
            result = run.get("metadata", {}).get("result", {})
            if result:
                row_count += result.get("rows_written", 0)
                file_count += len(result.get("exported_files", []))

        return {
            "export_id": export_id,
            "status": export.get("status"),
            "start_time": start_time,
            "end_time": end_time,
            "gcs_path": gcs_path,
            "file_count": file_count,
            "row_count": row_count,
        }
