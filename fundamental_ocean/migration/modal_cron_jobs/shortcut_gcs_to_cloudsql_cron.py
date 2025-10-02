#!/usr/bin/env python3
"""
Modal cron job for streaming benchmark traces from GCS to CloudSQL.

This job runs every hour and processes traces from the past 5 hours to ensure
we capture all data even if some runs fail. The 5-hour window provides overlap
to handle any temporary failures or delays.
"""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import modal  # type: ignore

from fundamental_ocean.utils.modal_utils import (
    benchmark_volume,
    POSTGRES_SECRET,
    GCS_SECRET,
)
from fundamental_ocean.migration.shortcut_gcs_to_cloudsql import GCSToCloudSQLMigrator
from fundamental_ocean.config import get_database_url, get_gcs_bucket
from fundamental_ocean.migration.modal_cron_jobs.modal_app import app


@app.function(
    schedule=modal.Cron(
        "30 * * * *"
    ),  # Run every hour at minute 30 (offset from LangSmith cron)
    secrets=[POSTGRES_SECRET, GCS_SECRET],
    volumes={"/data": benchmark_volume},
    timeout=18000,  # 5 hours timeout
    retries=modal.Retries(
        max_retries=4,  # Total of 5 attempts (1 initial + 4 retries)
        backoff_coefficient=2.0,
        initial_delay=60,  # Wait 1 minute before first retry
    ),
)
def shortcut_gcs_to_cloudsql(
    hours: int = 5,
    bucket: Optional[str] = None,
    dry_run: bool = False,
):
    """
    Stream benchmark traces from GCS to CloudSQL for the past 5 hours.
    """
    # Log start time
    start_time = datetime.now()
    print(f"🚀 Starting GCS to CloudSQL migration at {start_time}")
    print(f"📁 Working directory: {os.getcwd()}")
    print(
        f"🔑 Environment variables set: DATABASE_URL={'set' if 'DATABASE_URL' in os.environ else 'not set'}, "
        f"GCS_CREDENTIALS_JSON={'set' if 'GCS_CREDENTIALS_JSON' in os.environ else 'not set'}"
    )

    # Configuration
    days = hours / 24.0  # Convert hours to days for the migrator

    # Get configuration from environment/config
    try:
        cloudsql_connection = get_database_url()
        gcs_bucket = bucket or get_gcs_bucket()  # Use provided bucket or default
    except Exception as e:
        print(f"❌ Failed to get configuration: {e}")
        print("💡 Using environment variables directly")
        cloudsql_connection = os.environ.get("DATABASE_URL", "")
        gcs_bucket = bucket or os.environ.get("GCS_BUCKET", "shortcut-bg-task")

    print(f"🪣 GCS Bucket: {gcs_bucket}")
    print(f"📊 Processing traces from the past {hours} hours")

    # Calculate cutoff date
    cutoff_date = datetime.now(timezone.utc) - timedelta(hours=hours)
    print(f"📅 Processing traces created after: {cutoff_date.isoformat()}")

    try:
        # Initialize migrator with timeframe
        migrator = GCSToCloudSQLMigrator(
            cloudsql_connection_string=cloudsql_connection or "",
            gcs_bucket_name=gcs_bucket or "shortcut-bg-task",
            timeframe_days=int(days) if days else None,
        )

        # Connect to database
        migrator.connect_db()

        # Setup schema (idempotent - safe to run multiple times)
        print("📋 Ensuring database schema is up to date...")
        if not dry_run:
            migrator.setup_schema()
        else:
            print("🔍 Dry run: Skipping schema setup")

        # Migrate tasks from the past 5 hours
        print(f"\n🎯 Starting migration from GCS (past {hours} hours)...")
        if not dry_run:
            migrator.migrate_all_tasks()
        else:
            print("🔍 Dry run: Would migrate tasks but skipping actual migration")

        print("✅ GCS to CloudSQL migration completed successfully")

    except Exception as e:
        print(f"❌ Migration failed with error: {type(e).__name__}: {e}")
        raise
    finally:
        if "migrator" in locals():
            migrator.disconnect_db()

    # Log completion time
    end_time = datetime.now()
    duration = end_time - start_time
    print(f"⏱️ Migration completed in {duration.total_seconds():.2f} seconds")

    # Save a timestamp file to track runs
    timestamp_file = Path("/data/last_gcs_migration_timestamp.txt")
    timestamp_file.write_text(f"{end_time.isoformat()}\n")


@app.local_entrypoint()
def shortcut_gcs_to_cloudsql_main():
    """
    Local entrypoint for testing.
    Run with: modal run stream_gcs_to_cloudsql_cron.py
    """
    print("🏃 Running GCS to CloudSQL migration locally...")
    shortcut_gcs_to_cloudsql.remote()
