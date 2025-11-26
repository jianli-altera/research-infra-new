"""
Orchestrator for distributed trace conversion on Modal.

This module coordinates the parallel processing of trace data by:
1. Generating hour partitions for a date range
2. Checking which hours have already been processed
3. Submitting workers for unprocessed hours
4. Aggregating results and updating manifest
"""

import json
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import modal
import pytz

from .config import GCS_SECRET, INPUT_BUCKET, OUTPUT_BUCKET, app, trace_image
from .worker import process_hour_partition


def generate_hour_partitions(
    start_date: datetime,
    end_date: datetime,
) -> List[str]:
    """
    Generate list of hour partition paths for date range.

    Args:
        start_date: Start datetime (should be timezone-aware, PST)
        end_date: End datetime (should be timezone-aware, PST)

    Returns:
        List of hour paths like ["2025-11-10_00-01", "2025-11-10_01-02", ...]
    """
    hour_paths = []
    current = start_date.replace(minute=0, second=0, microsecond=0)

    while current < end_date:
        # Format: 2025-11-10_11-12 (hour range in PST)
        hour_str = current.strftime("%Y-%m-%d_%H-")
        next_hour = (current.hour + 1) % 24
        hour_str += f"{next_hour:02d}"

        hour_paths.append(hour_str)
        current = current + timedelta(hours=1)

    return hour_paths


@app.function(
    image=trace_image,
    secrets=[GCS_SECRET],
    timeout=300,  # 5 min for listing
)
def get_completed_hours(project_name: str) -> List[str]:
    """
    Get list of hours that have been successfully processed.

    Checks the output bucket for _SUCCESS marker files, which are only written
    after a partition has been fully and successfully processed.

    Returns:
        List of completed hour paths (only those with success markers)
    """
    import duckdb

    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not access_key or not secret_key:
        return []

    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)

    # List success marker files in conversations_job/ directory
    job_prefix = f"production/{project_name}/conversations_job"
    try:
        # Look for _SUCCESS marker files (written only after successful completion)
        result = con.execute(f"""
            SELECT file FROM glob('s3://{OUTPUT_BUCKET}/{job_prefix}/**/*._SUCCESS')
        """).fetchall()

        completed = []
        for row in result:
            # Extract hour from path like:
            # production/longcut-web/conversations_job/2025-11-10/11-12._SUCCESS
            path = row[0]
            parts = path.split("/")
            if len(parts) >= 2:
                date_part = parts[-2]  # e.g., "2025-11-10"
                marker_file = parts[-1]  # e.g., "11-12._SUCCESS"
                hour_part = marker_file.replace("._SUCCESS", "")  # e.g., "11-12"
                completed.append(f"{date_part}_{hour_part}")

        con.close()
        return completed

    except Exception as e:
        con.close()
        # If directory doesn't exist, return empty list
        if "does not exist" in str(e).lower() or "no files" in str(e).lower():
            return []
        raise


def run_extraction(
    project_name: str,
    start_date: datetime,
    end_date: datetime,
    min_turns: int = 1,
    only_successful: bool = False,
    force: bool = False,
    max_workers: int = 100,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """
    Run distributed extraction on Modal.

    By default, skips partitions that have already been successfully processed
    (indicated by _SUCCESS marker files). Use --force to reprocess all partitions.

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        start_date: Start datetime (PST timezone)
        end_date: End datetime (PST timezone)
        min_turns: Minimum turns per conversation
        only_successful: Only include successful runs
        force: If True, reprocess all partitions even if already completed
        max_workers: Maximum concurrent workers
        dry_run: If True, just show what would be processed

    Returns:
        Summary dict with results
    """
    print("=" * 80)
    print("MODAL TRACE CONVERSION")
    print("=" * 80)
    print(f"Project: {project_name}")
    print(f"Date range: {start_date.date()} to {end_date.date()}")
    print(f"Min turns: {min_turns}")
    print(f"Force reprocess: {force}")
    print(f"Max workers: {max_workers}")
    print()

    # Generate all hour partitions
    all_hours = generate_hour_partitions(start_date, end_date)
    print(f"Total hour partitions: {len(all_hours)}")

    # Check completed hours (unless force reprocessing)
    completed_hours = set()
    if not force:
        print("Checking for already processed hours (looking for _SUCCESS markers)...")
        with app.run():
            completed_hours = set(get_completed_hours.remote(project_name))
        print(f"Already completed: {len(completed_hours)} hours")
    else:
        print("Force mode: will reprocess all partitions")

    # Filter to unprocessed hours (or all hours if force=True)
    hours_to_process = [h for h in all_hours if h not in completed_hours]
    print(f"Hours to process: {len(hours_to_process)}")

    if dry_run:
        print("\n[DRY RUN] Would process the following hours:")
        for i, h in enumerate(hours_to_process[:20]):
            print(f"  {i + 1}. {h}")
        if len(hours_to_process) > 20:
            print(f"  ... and {len(hours_to_process) - 20} more")
        return {
            "status": "dry_run",
            "total_hours": len(all_hours),
            "completed_hours": len(completed_hours),
            "hours_to_process": len(hours_to_process),
        }

    if len(hours_to_process) == 0:
        print("\nNo hours to process!")
        return {
            "status": "complete",
            "total_hours": len(all_hours),
            "completed_hours": len(completed_hours),
            "processed_hours": 0,
        }

    # Submit workers
    print(f"\nSubmitting {len(hours_to_process)} workers to Modal...")
    print()

    results = []
    errors = []

    with app.run():
        # Use map for parallel execution
        # Modal will automatically limit concurrency based on account limits
        for result in process_hour_partition.map(
            [project_name] * len(hours_to_process),
            hours_to_process,
            [min_turns] * len(hours_to_process),
            [only_successful] * len(hours_to_process),
        ):
            if result["status"] == "success":
                results.append(result)
                print(
                    f"  [SUCCESS] {result['hour_path']}: {result['conversations_count']} conversations"
                )
            else:
                errors.append(result)
                print(
                    f"  [ERROR] {result['hour_path']}: {result.get('error', 'Unknown error')}"
                )

    # Aggregate statistics
    total_conversations = sum(r["conversations_count"] for r in results)
    total_turns = sum(r["stats"].get("total_turns", 0) for r in results)
    total_tokens = sum(r["stats"].get("total_tokens", 0) for r in results)
    total_cost = sum(r["stats"].get("total_cost", 0) for r in results)

    print()
    print("=" * 80)
    print("EXTRACTION COMPLETE")
    print("=" * 80)
    print(f"Processed hours: {len(results)}")
    print(f"Failed hours: {len(errors)}")
    print(f"Total conversations: {total_conversations:,}")
    print(f"Total turns: {total_turns:,}")
    if total_tokens > 0:
        print(f"Total tokens: {total_tokens:,}")
    if total_cost > 0:
        print(f"Total cost: ${total_cost:.4f}")

    if errors:
        print("\nFailed hours:")
        for err in errors[:10]:
            print(f"  - {err['hour_path']}: {err.get('error', 'Unknown')}")
        if len(errors) > 10:
            print(f"  ... and {len(errors) - 10} more")

    return {
        "status": "complete",
        "total_hours": len(all_hours),
        "processed_hours": len(results),
        "failed_hours": len(errors),
        "total_conversations": total_conversations,
        "total_turns": total_turns,
        "total_tokens": total_tokens,
        "total_cost": total_cost,
        "errors": [
            {"hour_path": e["hour_path"], "error": e.get("error")} for e in errors
        ],
    }


@app.function(
    image=trace_image,
    secrets=[GCS_SECRET],
    timeout=600,  # 10 min for manifest update
)
def update_manifest(
    project_name: str,
    results: Dict[str, Any],
) -> str:
    """
    Update the manifest file in GCS with processing results.

    Returns:
        Path to the manifest file
    """
    import json
    import os
    import tempfile

    import duckdb

    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    manifest = {
        "project_name": project_name,
        "updated_at": datetime.now().isoformat(),
        "total_hours_processed": results.get("processed_hours", 0),
        "total_conversations": results.get("total_conversations", 0),
        "total_turns": results.get("total_turns", 0),
        "total_tokens": results.get("total_tokens", 0),
        "total_cost": results.get("total_cost", 0),
        "failed_hours": results.get("errors", []),
    }

    # Write manifest to temp file
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(manifest, f, indent=2)
        tmp_path = f.name

    # Upload to GCS
    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)

    manifest_path = f"production/{project_name}/_metadata/manifest.json"
    gcs_path = f"s3://{OUTPUT_BUCKET}/{manifest_path}"

    # Read JSON and write to GCS
    con.execute(f"""
        COPY (SELECT * FROM read_json_auto('{tmp_path}'))
        TO '{gcs_path}'
        (FORMAT JSON)
    """)
    con.close()

    os.unlink(tmp_path)

    return f"gs://{OUTPUT_BUCKET}/{manifest_path}"
