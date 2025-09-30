#!/usr/bin/env python3
"""
Modal cron job for retrieving LangSmith traces from the longcut-benchmark project.

This job runs every hour and retrieves all runs from the past 5 hours to ensure
we capture all data even if some runs fail. The 5-hour window provides overlap
to handle any temporary failures or delays.
"""

import subprocess
import sys
from datetime import datetime
from pathlib import Path

import modal

# Add the parent directory to sys.path to allow imports
sys.path.insert(0, str(Path(__file__).parent))

from fundamental_ocean.migration.modal_cron_jobs.modal_app import (
    app,
    trace_volume,
    LANGSMITH_SECRET,
    POSTGRES_SECRET,
)


@app.function(
    schedule=modal.Cron("0 * * * *"),  # Run every hour at minute 0
    secrets=[LANGSMITH_SECRET, POSTGRES_SECRET],
    volumes={"/data": trace_volume},
    timeout=3600,  # 1 hour timeout
    retries=modal.Retries(
        max_retries=4,  # Total of 5 attempts (1 initial + 4 retries)
        backoff_coefficient=2.0,
        initial_delay=60,  # Wait 1 minute before first retry
    ),
)
def retrieve_langsmith_traces():
    """
    Retrieve LangSmith traces from the past 5 hours and save to database.
    """
    import os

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

    # Build the command
    cmd = [
        sys.executable,
        "-m",
        "fundamental_ocean.migration.langsmith_trace_retrieval",
        "--project",
        "longcut-benchmark",
        "--hours",
        "5",
        "--save-to-db",
    ]

    # Execute the retrieval script
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True,
        )

        print("✅ Trace retrieval completed successfully")
        print(f"📝 Output:\n{result.stdout}")

        if result.stderr:
            print(f"⚠️ Warnings:\n{result.stderr}")

    except subprocess.CalledProcessError as e:
        print(f"❌ Trace retrieval failed with exit code {e.returncode}")
        print(f"📝 Stdout:\n{e.stdout}")
        print(f"❌ Stderr:\n{e.stderr}")
        raise

    # Log completion time
    end_time = datetime.now()
    duration = end_time - start_time
    print(f"⏱️ Retrieval completed in {duration.total_seconds():.2f} seconds")

    # Save a timestamp file to track runs
    timestamp_file = Path("/data/last_run_timestamp.txt")
    timestamp_file.write_text(f"{end_time.isoformat()}\n")


@app.local_entrypoint()
def main():
    """
    Local entrypoint for testing.
    Run with: modal run langsmith_trace_retrieval_cron.py
    """
    print("🏃 Running LangSmith trace retrieval locally...")
    retrieve_langsmith_traces.remote()
