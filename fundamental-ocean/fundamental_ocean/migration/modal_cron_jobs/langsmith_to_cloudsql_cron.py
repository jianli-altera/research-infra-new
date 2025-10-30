#!/usr/bin/env python3
"""
Modal cron job for retrieving LangSmith traces from the longcut-benchmark project.

This job runs every hour and retrieves all runs from the past 5 hours to ensure
we capture all data even if some runs fail. The 5-hour window provides overlap
to handle any temporary failures or delays.

Uses LangSmith Bulk Export API to avoid rate limits.
"""

from datetime import datetime, timezone
from pathlib import Path

import modal

from fundamental_ocean.migration.langsmith_to_cloudsql import run_langsmith_export
from fundamental_ocean.migration.modal_cron_jobs.modal_app import app
from fundamental_ocean.utils.modal_utils import (
    GCS_SECRET,
    LANGSMITH_SECRET,
    trace_volume,
)


@app.function(
    schedule=modal.Cron("0 * * * *"),
    secrets=[LANGSMITH_SECRET, GCS_SECRET],
    volumes={"/data": trace_volume},
    timeout=18000,  # 5 hours
    retries=modal.Retries(max_retries=4, backoff_coefficient=2.0, initial_delay=60),
)
def langsmith_to_cloudsql_longcut_staging_cron(
    hours: int = 1,
    dry_run: bool = False,
    bucket: str = "longcut-langsmith-exports",
    prefix: str = "hourly_exports",
    error_threshold: float = 80.0,
):
    langsmith_to_cloudsql_cron_job(
        hours=hours,
        project="longcut-staging",
        dry_run=dry_run,
        bucket=bucket,
        prefix=prefix,
        error_threshold=error_threshold,
    )


@app.function(
    schedule=modal.Cron("0 * * * *"),
    secrets=[LANGSMITH_SECRET, GCS_SECRET],
    volumes={"/data": trace_volume},
    timeout=18000,  # 5 hours
    retries=modal.Retries(max_retries=4, backoff_coefficient=2.0, initial_delay=60),
)
def langsmith_to_cloudsql_longcut_benchmark_cron(
    hours: int = 1,
    dry_run: bool = False,
    bucket: str = "longcut-langsmith-exports",
    prefix: str = "hourly_exports",
    error_threshold: float = 80.0,
):
    langsmith_to_cloudsql_cron_job(
        hours=hours,
        project="longcut-benchmark",
        dry_run=dry_run,
        bucket=bucket,
        prefix=prefix,
        error_threshold=error_threshold,
    )


def langsmith_to_cloudsql_cron_job(
    hours: int = 1,
    project: str = "longcut-benchmark",
    dry_run: bool = False,
    bucket: str = "longcut-langsmith-exports",
    prefix: str = "hourly_exports",
    error_threshold: float = 80.0,
    start_time: datetime = None,
    end_time: datetime = None,
):
    """
    Modal cron job wrapper for LangSmith trace export.

    Retrieves LangSmith traces and saves to database. Runs every hour.

    Args:
        hours: Number of hours to look back from now (ignored if start_time/end_time provided)
        project: LangSmith project name
        dry_run: If True, skip database writes
        bucket: GCS bucket name
        prefix: Path prefix within bucket
        error_threshold: Error percentage threshold for filtering
        start_time: Optional specific start time (overrides hours)
        end_time: Optional specific end time (overrides hours)
    """
    job_start = datetime.now(timezone.utc)
    print(f"🚀 Starting LangSmith export at {job_start.isoformat()}")
    print(f"   Project: {project} | Hours: {hours} | Save to DB: {not dry_run}")
    if start_time and end_time:
        print(f"⏰ Time window: {start_time.isoformat()} to {end_time.isoformat()}")
    print(f"   Bucket: {bucket}/{prefix} | Error threshold: {error_threshold}%")

    try:
        run_langsmith_export(
            hours=hours,
            bucket=bucket,
            prefix=prefix,
            project=project,
            error_threshold=error_threshold,
            save_to_db=not dry_run,
            start_time=start_time,
            end_time=end_time,
        )

    except Exception as e:
        print(f"❌ Export failed: {type(e).__name__}: {e}")
        import traceback

        traceback.print_exc()
        raise

    # Log completion and save timestamp
    job_end = datetime.now(timezone.utc)
    duration = (job_end - job_start).total_seconds()
    print(f"⏱️ Completed in {duration:.2f} seconds")
    Path("/data/last_run_timestamp.txt").write_text(f"{job_end.isoformat()}\n")
