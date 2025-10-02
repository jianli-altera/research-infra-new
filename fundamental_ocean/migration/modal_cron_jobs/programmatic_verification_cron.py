#!/usr/bin/env python3
"""
Modal cron job for migrating programmatic verification scores.

This job runs every hour to migrate benchmark_programmatic_scores table entries
to the verification_results table with proper linking to executions. It processes
scores from the past 5 hours to ensure overlap and capture any delayed entries.
"""

import os
from datetime import datetime

import modal  # type: ignore
from fundamental_ocean.utils.modal_utils import (
    POSTGRES_SECRET,
)
from fundamental_ocean.migration.programmatic_verification_migration import (
    migrate_programmatic_scores,
)
from fundamental_ocean.config import get_database_url
import psycopg2
from fundamental_ocean.migration.modal_cron_jobs.modal_app import app


@app.function(
    schedule=modal.Cron("30 * * * *"),  # Run every hour at minute 15
    secrets=[POSTGRES_SECRET],
    timeout=18000,  # 5 hours timeout
    retries=modal.Retries(
        max_retries=4,  # Total of 5 attempts (1 initial + 4 retries)
        backoff_coefficient=2.0,
        initial_delay=60,  # Wait 1 minute before first retry
    ),
)
def programmatic_verification_to_cloudsql(
    hours: int = 5,
    batch_size: int = 1000,
    dry_run: bool = False,
):
    """
    Migrate programmatic verification scores to the verification_results table.
    """
    # Set up environment variables from Modal secrets
    if "POSTGRES_DATABASE_URL" in os.environ:
        os.environ["DATABASE_URL"] = os.environ["POSTGRES_DATABASE_URL"]

    print(
        f"🚀 Starting programmatic verification migration at {datetime.now().isoformat()}"
    )

    # Get database connection
    connection_string = get_database_url()
    if not connection_string:
        raise ValueError("DATABASE_URL not configured in Modal secrets")

    # Connect to database
    conn = None
    try:
        print("🔌 Connecting to database...")
        conn = psycopg2.connect(connection_string)
        conn.autocommit = False
        print("✅ Connected to database")

        # Run migration for the past hours with the specified batch size
        print(
            f"🔄 Starting migration with batch size: {batch_size}, hours back: {hours}"
        )
        stats = migrate_programmatic_scores(
            conn, batch_size=batch_size, dry_run=dry_run, hours_back=hours
        )

        # Print summary
        print("\n" + "=" * 50)
        print("📊 Migration Summary:")
        print(f"  Total records processed: {stats['total']}")
        print(f"  ✅ Successfully migrated: {stats['migrated']}")
        print(f"  ⏭️  Already exists: {stats['already_exists']}")
        print(f"  ❌ Trace not found: {stats['trace_not_found']}")
        print(f"  ❌ Errors: {stats['errors']}")
        print("=" * 50)

        if stats["trace_not_found"] > 0:
            print("\n⚠️  Some programmatic scores could not be linked to traces.")
            print("   This may happen if the traces haven't been migrated yet.")

        # Log results for monitoring
        if stats["migrated"] > 0:
            print(
                f"\n✅ Successfully migrated {stats['migrated']} new programmatic scores"
            )
        else:
            print("\n✅ No new programmatic scores to migrate")

    except Exception as e:
        print(f"❌ Migration failed: {e}")
        if conn:
            conn.rollback()
        import traceback

        traceback.print_exc()
        raise
    finally:
        if conn:
            conn.close()
            print("\n🔌 Disconnected from database")

    print(
        f"\n✅ Programmatic verification migration completed at {datetime.now().isoformat()}"
    )


@app.local_entrypoint()
def programmatic_verification_main():
    """
    Local entrypoint for testing.
    Run with: modal run programmatic_verification_cron.py
    """
    print("🏃 Running programmatic verification migration locally...")
    programmatic_verification_to_cloudsql.remote()
