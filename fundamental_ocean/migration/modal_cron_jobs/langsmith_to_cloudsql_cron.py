#!/usr/bin/env python3
"""
Modal cron job for retrieving LangSmith traces from the longcut-benchmark project.

This job runs every hour and retrieves all runs from the past 5 hours to ensure
we capture all data even if some runs fail. The 5-hour window provides overlap
to handle any temporary failures or delays.
"""

import os
from datetime import datetime, timedelta
from pathlib import Path

import modal  # type: ignore
from langsmith import Client  # type: ignore


from fundamental_ocean.utils.modal_utils import (
    trace_volume,
    LANGSMITH_SECRET,
    POSTGRES_SECRET,
)
from fundamental_ocean.migration.langsmith_export.langsmith_utils.batch_processor import (
    fetch_and_process_with_limit,
    save_threads_to_files,
)

from fundamental_ocean.migration.modal_cron_jobs.modal_app import app


@app.function(
    schedule=modal.Cron("0 * * * *"),  # Run every hour at minute 0
    secrets=[LANGSMITH_SECRET, POSTGRES_SECRET],
    volumes={"/data": trace_volume},
    timeout=18000,  # 5 hours timeout
    retries=modal.Retries(
        max_retries=4,  # Total of 5 attempts (1 initial + 4 retries)
        backoff_coefficient=2.0,
        initial_delay=60,  # Wait 1 minute before first retry
    ),
)
def langsmith_to_cloudsql(
    hours: int = 5,
    project: str = "longcut-benchmark",
    dry_run: bool = False,
):
    """
    Retrieve LangSmith traces from the past 5 hours and save to database.
    """
    # Set up environment variables from Modal secrets
    if "LANGSMITH_API_KEY" in os.environ:
        os.environ["LANGCHAIN_API_KEY"] = os.environ["LANGSMITH_API_KEY"]

    # Log start time
    start_time = datetime.now()
    print(f"🚀 Starting LangSmith trace retrieval at {start_time}")
    print(f"📁 Working directory: {os.getcwd()}")
    print(
        f"🔑 Environment variables set: LANGCHAIN_API_KEY={'set' if 'LANGCHAIN_API_KEY' in os.environ else 'not set'}, DATABASE_URL={'set' if 'DATABASE_URL' in os.environ else 'not set'}"
    )

    # Configuration
    error_threshold = 80.0
    save_to_db = not dry_run  # Don't save to DB if dry_run is True

    print(f"🔍 Retrieving traces from project '{project}' for the past {hours} hours")
    print(f"📊 Error threshold: {error_threshold}%")
    print(f"💾 Save to database: {save_to_db}")
    print(f"🔍 Dry run mode: {dry_run}")

    try:
        # Initialize LangSmith client
        client = Client()
        # Calculate start and end times from days/hours parameter
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)
        print(f"⏰ Using hours parameter: {hours} hours")
        print(f"🕒 Time window: {start_time.isoformat()} to {end_time.isoformat()}")

        # Fetch and process traces
        print("🎯 Starting trace retrieval...")
        threads = fetch_and_process_with_limit(
            client=client,
            project=project,
            start_time=start_time,
            end_time=end_time,
            limit=None,  # No limit
            metadata_filter=None,
            error_threshold=error_threshold,
            save_to_db=save_to_db,
        )

        # Skip saving to local files in Modal environment
        print(
            f"📦 Skipping local file save in Modal environment ({len(threads)} threads processed)"
        )
        save_threads_to_files(threads, project)

        print("✅ Trace retrieval completed successfully")

    except Exception as e:
        print(f"❌ Trace retrieval failed with error: {type(e).__name__}: {e}")
        raise

    # Log completion time
    end_time = datetime.now()
    duration = end_time - start_time
    print(f"⏱️ Retrieval completed in {duration.total_seconds():.2f} seconds")

    # Save a timestamp file to track runs
    timestamp_file = Path("/data/last_run_timestamp.txt")
    timestamp_file.write_text(f"{end_time.isoformat()}\n")


@app.local_entrypoint()
def langsmith_to_cloudsql_main():
    """
    Local entrypoint for testing.
    Run with: modal run langsmith_trace_retrieval_cron.py
    """
    print("🏃 Running LangSmith trace retrieval locally...")
    langsmith_to_cloudsql.remote()
