#!/usr/bin/env python3
"""
Backfill script to migrate historical benchmark run data from GCS bucket into PostgreSQL.

This script reads benchmark runs from GCS bucket gs://shortcut_bg_task/:
1. task/ - shortcut runs (benchmark_*)
2. benchmark_runs/ - longcut runs ({hash}_longcut_{timestamp}_{uid})

And populates the benchmark_runs table in PostgreSQL for faster access via /runs-light endpoint.

Usage:
    # Set DATABASE_URL environment variable
    export DATABASE_URL="postgresql://postgres:<password>@<ip>:5432/postgres"

    # Run backfill for all data
    python backfill_benchmark_runs.py

    # Run backfill for specific time range
    python backfill_benchmark_runs.py --hours 168  # Last 7 days

    # Dry run to see what would be backfilled
    python backfill_benchmark_runs.py --dry-run

    # Skip longcut or shortcut runs
    python backfill_benchmark_runs.py --skip-longcut
    python backfill_benchmark_runs.py --skip-shortcut
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Tuple

import psycopg2
from google.cloud import storage
from psycopg2.extras import Json

# Add parent directory to path to import from service module
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def get_db_connection(database_url: str):
    """Get a database connection from DATABASE_URL"""
    try:
        return psycopg2.connect(database_url)
    except Exception as e:
        logger.error(f"Failed to connect to database: {e}")
        return None


def parse_run_timestamp(run_id: str) -> Optional[datetime]:
    """Parse timestamp from shortcut run_id (e.g., benchmark_20241007_143022_a1b2c3d4)"""
    try:
        parts = run_id.split("_")
        if len(parts) >= 3 and parts[0] == "benchmark":
            date_str = parts[1]  # YYYYMMDD
            time_str = parts[2]  # HHMMSS
            timestamp_str = f"{date_str}_{time_str}"
            return datetime.strptime(timestamp_str, "%Y%m%d_%H%M%S").replace(
                tzinfo=timezone.utc
            )
    except Exception as e:
        logger.warning(f"Failed to parse timestamp from run_id {run_id}: {e}")
    return None


def parse_longcut_folder_name(
    folder_name: str,
) -> Tuple[str, str, Optional[datetime], str]:
    """
    Parse longcut folder name: {hash}_{description}_{timestamp}_{uid}
    Returns: (hash, description, timestamp, uid)
    """
    parts = folder_name.split("_")
    if len(parts) < 4:
        return ("", "", None, "")

    hash_id = parts[0]
    desc_name = parts[1]
    timestamp_str = parts[2]
    uid = parts[3] if len(parts) > 3 else ""

    # Parse timestamp
    try:
        timestamp = datetime.strptime(timestamp_str, "%Y%m%d%H%M%S").replace(
            tzinfo=timezone.utc
        )
    except Exception:
        timestamp = None

    return (hash_id, desc_name, timestamp, uid)


def load_json_from_gcs(bucket, blob_path: str) -> Optional[Dict]:
    """Load JSON file from GCS bucket"""
    try:
        blob = bucket.blob(blob_path)
        if blob.exists():
            content = blob.download_as_text()
            return json.loads(content)
    except Exception as e:
        logger.warning(f"Failed to load {blob_path}: {e}")
    return None


def run_exists_in_db(conn, run_id: str) -> bool:
    """Check if run already exists in database"""
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT 1 FROM benchmark_runs WHERE run_id = %s", (run_id,))
            return cursor.fetchone() is not None
    except Exception as e:
        logger.error(f"Failed to check if run exists: {e}")
        return False


def insert_benchmark_run(
    conn,
    run_id: str,
    benchmark_type: str,
    total_tasks: int,
    completed_stage1: int,
    failed_stage1: int,
    completed_verifications: int = 0,
    completed_programmatic: int = 0,
    expected_verifications_per_task: int = 0,
    expected_programmatic_per_task: int = 0,
    target_url: Optional[str] = None,
    api_url: Optional[str] = None,
    agent_commit_id: Optional[str] = None,
    metadata: Optional[Dict] = None,
    created_at: Optional[datetime] = None,
    fully_complete: bool = False,
    dry_run: bool = False,
) -> bool:
    """Insert a benchmark run record into the database"""
    if dry_run:
        logger.info(f"[DRY RUN] Would insert: {run_id} ({benchmark_type})")
        return True

    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO benchmark_runs (
                    run_id, benchmark_type, total_tasks,
                    completed_stage1, failed_stage1,
                    completed_verifications, completed_programmatic,
                    expected_verifications_per_task, expected_programmatic_per_task,
                    target_url, api_url, agent_commit_id, metadata,
                    created_at, fully_complete
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (run_id) DO NOTHING
                """,
                (
                    run_id,
                    benchmark_type,
                    total_tasks,
                    completed_stage1,
                    failed_stage1,
                    completed_verifications,
                    completed_programmatic,
                    expected_verifications_per_task,
                    expected_programmatic_per_task,
                    target_url,
                    api_url,
                    agent_commit_id,
                    Json(metadata or {}),
                    created_at,
                    fully_complete,
                ),
            )
            conn.commit()
            logger.info(f"✅ Inserted: {run_id} ({benchmark_type})")
            return True
    except Exception as e:
        logger.error(f"Failed to insert run {run_id}: {e}")
        conn.rollback()
        return False


def backfill_shortcut_runs(
    conn,
    hours: int = None,
    dry_run: bool = False,
) -> Tuple[int, int]:
    """
    Backfill shortcut benchmark runs from GCS bucket (gs://shortcut_bg_task/task/).

    Returns: (processed_count, inserted_count)
    """
    logger.info("🔍 Scanning for shortcut runs in GCS bucket (task/)...")

    BUCKET_NAME = "shortcut_bg_task"
    PREFIX = "task/"

    # Initialize GCS client
    try:
        gcs_client = storage.Client()
        bucket = gcs_client.bucket(BUCKET_NAME)
        logger.info("Successfully connected to GCS")
    except Exception as e:
        logger.error(f"Failed to connect to GCS: {e}")
        return (0, 0)

    # List all benchmark directories under task/
    benchmark_dirs = []
    blobs = bucket.list_blobs(prefix=PREFIX, delimiter="/")
    list(blobs)  # Consume iterator

    for prefix in blobs.prefixes:
        dir_name = prefix.rstrip("/").split("/")[-1]
        if dir_name.startswith("benchmark"):
            benchmark_dirs.append(dir_name)

    logger.info(f"Found {len(benchmark_dirs)} potential shortcut runs")

    # Filter by time if specified
    if hours:
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours)
        filtered_dirs = []
        for dir_name in benchmark_dirs:
            run_time = parse_run_timestamp(dir_name)
            if run_time and run_time >= cutoff_time:
                filtered_dirs.append(dir_name)
        benchmark_dirs = filtered_dirs
        logger.info(f"Filtered to {len(benchmark_dirs)} runs within last {hours} hours")

    processed = 0
    inserted = 0

    for run_id in benchmark_dirs:
        processed += 1

        # Check if already exists
        if not dry_run and run_exists_in_db(conn, run_id):
            logger.info(f"⏭️  Skipping {run_id} (already exists)")
            continue

        # Load metadata from GCS
        metadata_path = f"task/{run_id}/metadata.json"
        metadata = load_json_from_gcs(bucket, metadata_path)

        # Count task files to get total tasks
        task_blobs = bucket.list_blobs(prefix=f"task/{run_id}/task_")
        task_files = list(task_blobs)
        total_tasks = len([b for b in task_files if b.name.endswith(".json")])

        # Parse timestamp from run_id
        created_at = parse_run_timestamp(run_id)

        # Extract metadata fields
        target_url = metadata.get("target_url", "") if metadata else ""
        agent_commit_id = metadata.get("agent_commit_id", "") if metadata else ""

        # Insert into database
        success = insert_benchmark_run(
            conn=conn,
            run_id=run_id,
            benchmark_type="shortcut",
            total_tasks=total_tasks,
            completed_stage1=total_tasks,
            failed_stage1=0,  # Historical data doesn't track this
            completed_verifications=0,  # Historical data doesn't track this
            completed_programmatic=0,  # Historical data doesn't track this
            expected_verifications_per_task=0,
            expected_programmatic_per_task=0,
            target_url=target_url,
            agent_commit_id=agent_commit_id,
            metadata=metadata,
            created_at=created_at,
            fully_complete=True,
            dry_run=dry_run,
        )

        if success:
            inserted += 1

    return (processed, inserted)


def backfill_longcut_runs(
    conn,
    hours: int = None,
    dry_run: bool = False,
    max_runs: int = None,
) -> Tuple[int, int]:
    """
    Backfill longcut benchmark runs from GCS bucket.

    Returns: (processed_count, inserted_count)
    """
    logger.info("🔍 Scanning for longcut runs in GCS bucket...")

    BUCKET_NAME = "shortcut_bg_task"
    PREFIX = "benchmark_runs/"

    # Initialize GCS client
    try:
        gcs_client = storage.Client()
        bucket = gcs_client.bucket(BUCKET_NAME)
        logger.info("Successfully connected to GCS")
    except Exception as e:
        logger.error(f"Failed to connect to GCS: {e}")
        return (0, 0)

    # List all benchmark directories
    benchmark_dirs = []
    blobs = bucket.list_blobs(prefix=PREFIX, delimiter="/")
    list(blobs)  # Consume iterator

    for prefix in blobs.prefixes:
        benchmark_name = prefix.rstrip("/").split("/")[-1]
        if benchmark_name:
            benchmark_dirs.append(benchmark_name)

    logger.info(f"Found {len(benchmark_dirs)} potential longcut runs")

    # Filter by time and type
    if hours:
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours)
    else:
        cutoff_time = None

    valid_benchmarks = []
    for benchmark_dir_name in benchmark_dirs:
        hash_id, desc_name, timestamp, uid = parse_longcut_folder_name(
            benchmark_dir_name
        )

        # Only process longcut benchmarks
        if desc_name == "longcut":
            if cutoff_time is None or (timestamp and timestamp >= cutoff_time):
                valid_benchmarks.append((timestamp, benchmark_dir_name))

    # Sort by timestamp (newest first)
    valid_benchmarks.sort(reverse=True, key=lambda x: x[0] if x[0] else datetime.min)

    # Limit if specified
    if max_runs:
        valid_benchmarks = valid_benchmarks[:max_runs]

    logger.info(f"Processing {len(valid_benchmarks)} longcut runs")

    processed = 0
    inserted = 0

    for timestamp, benchmark_id in valid_benchmarks:
        processed += 1

        # Check if already exists
        if not dry_run and run_exists_in_db(conn, benchmark_id):
            logger.info(f"⏭️  Skipping {benchmark_id} (already exists)")
            continue

        # Load metadata
        metadata_path = f"benchmark_runs/{benchmark_id}/metadata.json"
        metadata = load_json_from_gcs(bucket, metadata_path)

        if not metadata:
            logger.warning(f"No metadata found for {benchmark_id}, skipping")
            continue

        # Extract fields from metadata
        # total_tasks = metadata.get("num_tasks", 0)
        target_url = metadata.get("target_url", "")
        api_url = metadata.get("api_url", "")

        # Load status file to get completion counts
        status_path = f"benchmark_runs/{benchmark_id}/status.json"
        status = load_json_from_gcs(bucket, status_path)

        completed_tasks = 0
        failed_tasks = 0

        if status:
            status_counts = status.get("status_counts", {})
            completed_tasks = status_counts.get("SUCCESS", 0)
            failed_tasks = status_counts.get("FAILED", 0)
        else:
            # Fallback: count task result files
            task_blobs = bucket.list_blobs(
                prefix=f"benchmark_runs/{benchmark_id}/results/"
            )
            for blob in task_blobs:
                if blob.name.endswith(".json"):
                    try:
                        task_data = json.loads(blob.download_as_text())
                        if task_data.get("success"):
                            completed_tasks += 1
                        else:
                            failed_tasks += 1
                    except Exception:
                        pass

        # Determine if fully complete
        running_tasks = total_tasks - completed_tasks - failed_tasks
        fully_complete = running_tasks == 0 and total_tasks > 0

        # Insert into database
        success = insert_benchmark_run(
            conn=conn,
            run_id=benchmark_id,
            benchmark_type="longcut",
            total_tasks=total_tasks,
            completed_stage1=total_tasks,
            failed_stage1=0,  # Historical data doesn't track this
            completed_verifications=0,  # Historical data doesn't track this
            completed_programmatic=0,  # Historical data doesn't track this
            expected_verifications_per_task=total_tasks,
            expected_programmatic_per_task=total_tasks,
            target_url=target_url,
            api_url=api_url,
            metadata=metadata,
            created_at=timestamp,
            fully_complete=True,
            dry_run=dry_run,
        )

        if success:
            inserted += 1

    return (processed, inserted)


def main():
    parser = argparse.ArgumentParser(
        description="Backfill benchmark runs from GCS/filesystem into PostgreSQL"
    )
    parser.add_argument(
        "--hours",
        type=int,
        help="Only backfill runs from the last N hours (default: all)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be backfilled without actually inserting",
    )
    parser.add_argument(
        "--skip-shortcut",
        action="store_true",
        help="Skip backfilling shortcut runs",
    )
    parser.add_argument(
        "--skip-longcut",
        action="store_true",
        help="Skip backfilling longcut runs",
    )
    parser.add_argument(
        "--max-longcut-runs",
        type=int,
        default=100,
        help="Maximum number of longcut runs to process (default: 100)",
    )
    parser.add_argument(
        "--database-url",
        type=str,
        help="PostgreSQL connection string (default: from DATABASE_URL env var)",
    )

    args = parser.parse_args()

    # Get database URL
    database_url = args.database_url or os.getenv("DATABASE_URL")
    if not database_url:
        logger.error(
            "❌ DATABASE_URL not provided. Set it via --database-url or environment variable."
        )
        sys.exit(1)

    # Connect to database
    conn = get_db_connection(database_url)
    if not conn:
        logger.error("❌ Failed to connect to database")
        sys.exit(1)

    logger.info("✅ Connected to database")

    if args.dry_run:
        logger.info("🔍 DRY RUN MODE - No data will be inserted")

    total_processed = 0
    total_inserted = 0

    # Backfill shortcut runs
    if not args.skip_shortcut:
        logger.info("\n" + "=" * 60)
        logger.info("BACKFILLING SHORTCUT RUNS")
        logger.info("=" * 60)
        processed, inserted = backfill_shortcut_runs(
            conn=conn,
            hours=args.hours,
            dry_run=args.dry_run,
        )
        logger.info(f"📊 Shortcut: Processed {processed}, Inserted {inserted}")
        total_processed += processed
        total_inserted += inserted

    # Backfill longcut runs
    if not args.skip_longcut:
        logger.info("\n" + "=" * 60)
        logger.info("BACKFILLING LONGCUT RUNS")
        logger.info("=" * 60)
        processed, inserted = backfill_longcut_runs(
            conn=conn,
            hours=args.hours,
            dry_run=args.dry_run,
            max_runs=args.max_longcut_runs,
        )
        logger.info(f"📊 Longcut: Processed {processed}, Inserted {inserted}")
        total_processed += processed
        total_inserted += inserted

    # Final summary
    logger.info("\n" + "=" * 60)
    logger.info("BACKFILL COMPLETE")
    logger.info("=" * 60)
    logger.info(f"📊 Total Processed: {total_processed}")
    logger.info(f"✅ Total Inserted: {total_inserted}")

    if args.dry_run:
        logger.info("🔍 This was a DRY RUN - no data was actually inserted")

    conn.close()


if __name__ == "__main__":
    main()
