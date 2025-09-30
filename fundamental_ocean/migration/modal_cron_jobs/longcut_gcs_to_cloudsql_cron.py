#!/usr/bin/env python3
"""
Modal cron job for linking GCS benchmark runs to existing LangSmith traces in PostgreSQL.

This job runs every hour and processes benchmark runs from the past 5 hours to ensure
we capture all benchmarks even if some runs are delayed. The 5-hour window provides overlap
to handle any temporary failures or delays in benchmark execution.

The job:
1. Scans GCS for benchmark runs with run_id in metadata.json
2. Matches run_id to agent_trace.langgraph_trace.metadata.client_id in PostgreSQL
3. Updates the traces to be source=benchmark and adds verification results
4. Inserts verifier traces and verification results
"""

import os
import sys
from datetime import datetime
from pathlib import Path
import psycopg2
import json

import modal

# Add the parent directory to sys.path to allow imports
sys.path.insert(0, str(Path(__file__).parent))

from fundamental_ocean.migration.modal_cron_jobs.modal_app import (
    app,
    benchmark_volume,
    POSTGRES_SECRET,
    GCS_SECRET,
)
from fundamental_ocean.migration.longcut_gcs_to_cloudsql import (
    link_gcs_benchmarks_to_traces,
)


@app.function(
    schedule=modal.Cron("15 * * * *"),  # Run every hour at minute 0
    secrets=[POSTGRES_SECRET, GCS_SECRET],
    volumes={"/data": benchmark_volume},
    timeout=3600,  # 1 hour timeout
    retries=modal.Retries(
        max_retries=4,  # Total of 5 attempts (1 initial + 4 retries)
        backoff_coefficient=2.0,
        initial_delay=60,  # Wait 1 minute before first retry
    ),
)
def longcut_gcs_to_cloudsql():
    """
    Link GCS benchmark runs from the past 5 hours to PostgreSQL traces.
    """
    # Log start time
    start_time = datetime.now()
    print(f"🚀 Starting GCS to CloudSQL benchmark linking at {start_time}")
    print(f"📁 Working directory: {os.getcwd()}")

    # Verify environment variables
    required_env_vars = ["DATABASE_URL", "GCS_BUCKET", "GCS_CREDENTIALS_JSON"]
    env_status = {
        var: "set" if var in os.environ else "not set" for var in required_env_vars
    }
    print(f"🔑 Environment variables: {env_status}")

    missing_vars = [var for var, status in env_status.items() if status == "not set"]
    if missing_vars:
        raise ValueError(f"Missing required environment variables: {missing_vars}")

    # Configuration
    bucket_name = os.environ["GCS_BUCKET"]
    hours = 5  # Process benchmarks from the past 5 hours
    limit = None  # No limit on number of benchmarks to process
    dry_run = False  # Actually perform the updates

    print(f"🪣 GCS bucket: {bucket_name}")
    print(f"🕐 Processing benchmarks from the past {hours} hours")
    print(f"🔢 Limit: {'None' if limit is None else limit}")
    print(f"🔍 Dry run: {dry_run}")

    # Connect to database
    conn = None
    try:
        print("🔌 Connecting to CloudSQL...")
        connection_string = os.environ["DATABASE_URL"]
        conn = psycopg2.connect(connection_string)
        conn.autocommit = False
        print("✅ Connected to CloudSQL")

        # Run the linking process
        print("🔗 Starting benchmark linking process...")
        link_gcs_benchmarks_to_traces(
            conn, bucket_name, limit=limit, dry_run=dry_run, hours=hours
        )

        print("✅ Benchmark linking completed successfully")

    except Exception as e:
        print(f"❌ Benchmark linking failed with error: {type(e).__name__}: {e}")
        import traceback

        traceback.print_exc()
        raise
    finally:
        if conn:
            conn.close()
            print("🔌 Disconnected from CloudSQL")

    # Log completion time
    end_time = datetime.now()
    duration = end_time - start_time
    print(f"⏱️ Linking completed in {duration.total_seconds():.2f} seconds")

    # Save a summary file to track runs
    summary = {
        "timestamp": end_time.isoformat(),
        "duration_seconds": duration.total_seconds(),
        "bucket": bucket_name,
        "hours_processed": hours,
        "status": "success",
    }

    summary_file = Path("/data/longcut_gcs_to_cloudsql_last_run.json")
    summary_file.write_text(json.dumps(summary, indent=2))
    print(f"📝 Summary saved to {summary_file}")


@app.local_entrypoint()
def longcut_gcs_to_cloudsql_main():
    """
    Local entrypoint for testing.
    Run with: modal run longcut_gcs_to_cloudsql_cron.py
    """
    print("🏃 Running GCS to CloudSQL linking locally...")
    longcut_gcs_to_cloudsql.remote()
