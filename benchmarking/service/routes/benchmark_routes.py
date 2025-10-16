import asyncio
import glob
import json
import logging
import os
import re
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import boto3
import modal
from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse
from google.cloud import storage

from benchmarking.service.constants import SHORTCUT_RUNNER_APP_NAME
from benchmarking.service.database import BenchmarkDatabase
from benchmarking.service.utils import (
    StartBenchmarkRequest,
    StartLongcutBenchmarkRequest,
    load_run_metadata,
    load_run_tasks,
    parse_run_timestamp,
    runs_cache,
)
from benchmarking.type.event import LongcutPrompt, LongcutRunDefinition, TaskDefinition
from fundamental_ocean import Ocean

# Create router instance
benchmark_router = APIRouter()
db = BenchmarkDatabase()  # Add database instance


def extract_user_from_auth_header(
    authorization: Optional[str] = Header(None),
) -> Optional[str]:
    """
    Extract username from authorization header.

    Expected header: Authorization: Bearer <jwt_token>
    The JWT token contains user information including email.
    For now, we'll extract a simple identifier from the token.
    """
    print(f"Extracting user from authorization header: {authorization}")
    if not authorization:
        return None

    if not authorization.startswith("Bearer "):
        return None

    token = authorization[7:]  # Remove "Bearer " prefix

    if not token:
        return None

    try:
        # Simple extraction - take first 8 characters as identifier
        return token[:8] if len(token) >= 8 else token
    except Exception:
        return None


def parse_longcut_folder_name(
    folder_name: str,
) -> Tuple[str, str, datetime, Optional[int]]:
    """
    Parse longcut folder naming format: {8-char-hash}_{descriptive_name}_{timestamp}_{optional_number}

    Returns:
        Tuple of (hash, descriptive_name, timestamp, optional_number)
    """
    pattern = r"^([a-f0-9]{8})_([a-z]+)_(\d{8}_\d{6})(?:_(\d+))?$"
    match = re.match(pattern, folder_name)
    if not match:
        return None, None, None, None

    hash_id = match.group(1)
    desc_name = match.group(2)
    timestamp_str = match.group(3)
    optional_num = int(match.group(4)) if match.group(4) else None

    # Parse timestamp
    try:
        timestamp = datetime.strptime(timestamp_str, "%Y%m%d_%H%M%S").replace(
            tzinfo=timezone.utc
        )
    except ValueError:
        timestamp = None

    return hash_id, desc_name, timestamp, optional_num


def get_longcut_object_type(descriptive_name: str) -> str:
    """
    Determine what type of longcut object based on descriptive name.

    Returns one of: 'benchmark', 'run', 'verification', 'unknown'
    """
    if descriptive_name == "longcut":
        return "benchmark"
    elif descriptive_name == "run":
        return "run"
    elif descriptive_name in ["vf", "verify", "verification"]:
        return "verification"
    else:
        return "unknown"


async def list_shortcut_runs(hours: int = 48) -> List[Dict]:
    """
    List shortcut benchmark runs from /data/task directory.

    Returns list of BenchmarkRun-compatible dictionaries.
    """
    shortcut_runs = []
    base_dir = "/data/task"
    pattern = os.path.join(base_dir, "benchmark*")

    # Use asyncio.to_thread for glob and isdir operations
    def get_run_dirs():
        return [d for d in glob.glob(pattern) if os.path.isdir(d)]

    run_dirs = await asyncio.to_thread(get_run_dirs)

    # Filter runs by timestamp
    cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours)
    filtered_dirs = []

    for run_dir in run_dirs:
        run_id = os.path.basename(run_dir)
        run_time = parse_run_timestamp(run_id)
        if run_time and run_time >= cutoff_time:
            filtered_dirs.append(run_dir)

    # Build run data
    for run_dir in filtered_dirs:
        run_id = os.path.basename(run_dir)

        # Check cache first
        cache_key = f"run:{run_id}"
        cached_run = runs_cache.get(cache_key)

        if cached_run:
            # Use cached data but remove tasks for list endpoint
            logging.info(f"Using cached run: {run_id}")
            # Create a copy without tasks field
            run_info_without_tasks = {
                k: v for k, v in cached_run.items() if k != "tasks"
            }
            # Add type field to distinguish from longcut
            run_info_without_tasks["type"] = "shortcut"
            # Ensure timestamp field exists in cached data
            if "timestamp" not in run_info_without_tasks:
                run_timestamp = parse_run_timestamp(run_id)
                run_info_without_tasks["timestamp"] = (
                    run_timestamp.isoformat() if run_timestamp else ""
                )
            shortcut_runs.append(run_info_without_tasks)
        else:
            # Load from filesystem using async functions (without conversation parts for listing)
            logging.info(f"Loading run from filesystem: {run_id}")
            metadata = await load_run_metadata(run_dir)
            tasks = await load_run_tasks(run_dir)

            # Parse timestamp from run_id for shortcut runs
            run_timestamp = parse_run_timestamp(run_id)

            run_info = {
                "run_id": run_id,
                "type": "shortcut",  # Add type field
                "timestamp": run_timestamp.isoformat()
                if run_timestamp
                else "",  # Add timestamp field
                "target_url": metadata.target_url if metadata else "",
                "pr_link": metadata.pr_link if metadata else "",
                "agent_commit_id": metadata.agent_commit_id
                if metadata and hasattr(metadata, "agent_commit_id")
                else "",
                "total_tasks": len(tasks),
                "completed_tasks": sum(
                    1 for t in tasks if t["status"] == "completed" and t["success"]
                ),
                "failed_tasks": sum(
                    1
                    for t in tasks
                    if t["status"] in ["error", "completed"]
                    and not t.get("success", False)
                ),
                "running_tasks": sum(1 for t in tasks if t["status"] == "running"),
                "verifying_tasks": sum(1 for t in tasks if t["status"] == "verifying"),
                # Don't include tasks in list endpoint
            }
            shortcut_runs.append(run_info)

            # Cache WITH tasks for the individual run endpoint
            # but return WITHOUT tasks for the list endpoint
            run_info_with_tasks = {**run_info, "tasks": tasks}

            # Cache only if all tasks are completed or errored (no running or verifying)
            active_tasks = sum(
                1 for t in tasks if t["status"] in ["running", "verifying"]
            )
            if active_tasks == 0 and len(tasks) > 0:
                logging.info(f"Caching run: {run_id}")
                runs_cache[cache_key] = run_info_with_tasks  # Cache with tasks

    return shortcut_runs


async def list_longcut_runs(hours: int = 48, max_benchmarks: int = 10) -> List[Dict]:
    """
    List longcut benchmark runs from /data/benchmark_runs directory.

    Returns list of LongcutBenchmarkRunHttp-compatible dictionaries.
    """
    import time

    print("Listing longcut runs")

    # GCS bucket configuration
    PROJECT_ID = "shortcut-466606"
    BUCKET_NAME = "shortcut_bg_task"
    PREFIX = "benchmark_runs/"

    runs_data = []

    # Initialize GCS client for efficient listing
    gcs_client = None
    try:
        gcs_client = storage.Client()
        bucket = gcs_client.bucket(BUCKET_NAME)
        logging.info("Successfully initialized GCS client")
    except Exception as e:
        logging.error(f"Failed to initialize GCS client: {e}")
        return runs_data

    # Initialize DynamoDB client for fetching run statuses
    ddb_client = None
    try:
        sts = boto3.client("sts", region_name="us-west-1")
        creds_response = sts.assume_role_with_web_identity(
            RoleArn="arn:aws:iam::411731113094:role/longcut-zweihander-modal-runner",
            RoleSessionName="longcut-zweihander-modal-runner",
            WebIdentityToken=os.getenv("MODAL_IDENTITY_TOKEN"),
        )["Credentials"]

        boto3_creds = {
            "aws_access_key_id": creds_response["AccessKeyId"],
            "aws_secret_access_key": creds_response["SecretAccessKey"],
            "aws_session_token": creds_response["SessionToken"],
        }

        ddb_client = boto3.client("dynamodb", region_name="us-west-1", **boto3_creds)
        logging.info("Successfully authenticated with DynamoDB for status fetching")
    except Exception as e:
        logging.warning(
            f"Failed to authenticate with DynamoDB: {e}. Will proceed without status info."
        )

    start_time = time.time()

    try:
        # Get all benchmark directories using GCS API with delimiter for virtual directories
        # This is MUCH faster than file system operations on FUSE mounts
        benchmark_dirs = []

        # Use delimiter='/' to get only the top-level "directories" under benchmark_runs/
        # This returns prefixes like "benchmark_runs/{benchmark_id}/" without recursing
        blobs = bucket.list_blobs(prefix=PREFIX, delimiter="/")
        list(blobs)

        # The prefixes represent virtual directories
        for prefix in blobs.prefixes:
            # Remove the base prefix and trailing slash to get the benchmark directory name
            benchmark_name = prefix.rstrip("/").split("/")[-1]
            if benchmark_name:  # Ensure it's not empty
                benchmark_dirs.append(benchmark_name)

        logging.info(f"Found {len(benchmark_dirs)} benchmark directories via GCS API")

        # Filter by timestamp
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours)

        # Sort by timestamp (newest first) and limit processing
        valid_benchmarks = []
        for benchmark_dir_name in benchmark_dirs:
            hash_id, desc_name, timestamp, _ = parse_longcut_folder_name(
                benchmark_dir_name
            )
            if desc_name == "longcut" and timestamp and timestamp >= cutoff_time:
                valid_benchmarks.append((timestamp, benchmark_dir_name))

        valid_benchmarks.sort(reverse=True, key=lambda x: x[0])
        valid_benchmarks = valid_benchmarks[:max_benchmarks]  # Limit to prevent timeout

        logging.info(
            f"Processing {len(valid_benchmarks)} longcut benchmarks (limited to {max_benchmarks})"
        )

        # Pre-fetch all metadata files in parallel for even better performance
        metadata_cache = {}

        def fetch_metadata(benchmark_name):
            """Helper function to fetch metadata from GCS"""
            try:
                metadata_blob_path = f"{PREFIX}{benchmark_name}/metadata.json"
                metadata_blob = bucket.blob(metadata_blob_path)
                if metadata_blob.exists():
                    return benchmark_name, json.loads(metadata_blob.download_as_text())
            except Exception as e:
                logging.warning(f"Failed to fetch metadata for {benchmark_name}: {e}")
            return benchmark_name, {}

        # Use ThreadPoolExecutor for parallel metadata fetching
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [
                executor.submit(fetch_metadata, bm[1]) for bm in valid_benchmarks
            ]
            for future in as_completed(futures):
                benchmark_name, metadata = future.result()
                if metadata:
                    metadata_cache[benchmark_name] = metadata

        # Collect all run IDs using GCS API for maximum performance
        run_ids_to_fetch = []
        benchmark_run_map = {}  # Maps benchmark_id to list of run_ids

        if ddb_client:
            # Use batch listing with GCS API to get all run IDs efficiently
            for _, benchmark_dir_name in valid_benchmarks:
                try:
                    # List all objects under this benchmark prefix
                    # Structure: benchmark_runs/{benchmark_id}/{task_id}/{run_id}/...
                    benchmark_prefix = f"{PREFIX}{benchmark_dir_name}/"

                    # Get all blobs under this benchmark
                    # We only need the paths, not the actual blob data
                    blobs = bucket.list_blobs(prefix=benchmark_prefix, max_results=1000)

                    run_ids_for_benchmark = set()
                    for blob in blobs:
                        # Parse the path to extract run_id
                        # Path format: benchmark_runs/{benchmark_id}/{task_id}/{run_id}/{file}
                        parts = blob.name.split("/")
                        if (
                            len(parts) >= 4
                        ):  # Has at least benchmark_runs/benchmark/task/run/
                            run_id = parts[3]  # The 4th component is the run_id
                            if run_id and run_id not in run_ids_for_benchmark:
                                run_ids_for_benchmark.add(run_id)
                                run_ids_to_fetch.append(run_id)

                    benchmark_run_map[benchmark_dir_name] = list(run_ids_for_benchmark)

                except Exception as e:
                    logging.warning(
                        f"Error collecting run IDs from {benchmark_dir_name}: {e}"
                    )

            logging.info(
                f"Collected {len(run_ids_to_fetch)} run IDs to fetch from DynamoDB"
            )

        # Batch fetch statuses from DynamoDB
        run_status_map = {}
        if ddb_client and run_ids_to_fetch:
            try:
                # DynamoDB batch_get_item has a limit of 100 items per request
                for i in range(0, len(run_ids_to_fetch), 100):
                    batch = run_ids_to_fetch[i : i + 100]
                    keys = [{"run": {"S": run_id}} for run_id in batch]

                    response = ddb_client.batch_get_item(
                        RequestItems={"longcut-zweihander-ddb": {"Keys": keys}}
                    )

                    # Parse response and populate status map
                    for item in response.get("Responses", {}).get(
                        "longcut-zweihander-ddb", []
                    ):
                        run_id = item.get("run", {}).get("S")
                        status = item.get("status", {}).get("S", "UNKNOWN")
                        if run_id:
                            run_status_map[run_id] = status

                logging.info(f"Fetched {len(run_status_map)} statuses from DynamoDB")
            except Exception as e:
                logging.error(f"Failed to batch fetch statuses from DynamoDB: {e}")

        for idx, (timestamp, benchmark_dir_name) in enumerate(valid_benchmarks):
            # Check if we're taking too long (15 second soft limit)
            if time.time() - start_time > 15:
                logging.warning(
                    f"Longcut listing timeout after {idx} benchmarks, returning partial results"
                )
                break

            # Check cache first
            cache_key = f"longcut:{benchmark_dir_name}"
            cached_run = runs_cache.get(cache_key)

            # if cached_run:
            #     # Use cached data without task_groups for list endpoint
            #     logging.info(f"Using cached longcut run: {benchmark_dir_name}")
            #     run_info_without_tasks = {
            #         k: v for k, v in cached_run.items() if k != "task_groups"
            #     }
            #     run_info_without_tasks["type"] = "longcut"
            #     runs_data.append(run_info_without_tasks)
            #     continue

            # Use pre-fetched metadata from cache
            metadata = metadata_cache.get(benchmark_dir_name, {})
            if not metadata:
                logging.warning(f"No metadata found for {benchmark_dir_name}")

            # For listing, we just need summary info from metadata
            # Skip the expensive nested directory traversal for better performance!
            total_task_runs = 0
            total_task_vals = 0

            tasks = metadata.get("tasks", {})
            vals = metadata.get("vals", {})

            if metadata.get("task_type") == "tag":
                task_map = {}
                val_map = {}

                for tag, count in tasks.items():
                    tasks_from_tag = await db.get_test_cases_paginated(
                        tags=[tag], page_size=10000
                    )
                    for task in tasks_from_tag:
                        task_map[task["task_id"]] = (
                            task_map.get(task["task_id"], 0) + count
                        )
                        val_map[task["task_id"]] = (
                            val_map.get(task["task_id"], 0) + vals.get(tag, 0) * count
                        )
            else:
                task_map = {task_id: count for task_id, count in tasks.items()}
                val_map = {task_id: count for task_id, count in vals.items()}

            for task_id, task_count in task_map.items():
                total_task_runs += task_count
                total_task_vals += val_map.get(task_id, 0) * task_count

            # Aggregate status information from DynamoDB for this benchmark
            status_counts = {}
            if ddb_client and benchmark_dir_name in benchmark_run_map:
                # Use the pre-collected run IDs from benchmark_run_map
                # This avoids another GCS API call
                for run_id in benchmark_run_map[benchmark_dir_name]:
                    status = run_status_map.get(run_id, "UNKNOWN")
                    status_counts[status] = status_counts.get(status, 0) + 1

            # For list view, return NO task_groups - they'll be loaded on demand
            # This dramatically improves listing performance
            run_data = {
                "timestamp": timestamp.isoformat() if timestamp else "",
                "modal_url": "",  # Would need to be extracted from metadata
                "benchmark_id": benchmark_dir_name or "",
                # NO task_groups in list view - load on demand via /runs/{benchmark_id}/longcut-details
                # Additional fields to make it distinguishable from shortcut runs
                "type": "longcut",
                "target_url": metadata.get("url", "") if metadata else "",
                "api_url": metadata.get("api_url", "https://automation.shortcut.ai")
                if metadata
                else "https://automation.shortcut.ai",  # Get api_url from metadata
                "total_runs": total_task_runs if total_task_runs is not None else 0,
                "total_vals": total_task_vals if total_task_vals is not None else 0,
                "completed_runs": status_counts.get("SUCCESS", 0)
                if status_counts
                else 0,
                "failed_runs": status_counts.get("FAILED", 0) if status_counts else 0,
                "running_runs": status_counts.get("RUNNING", 0) if status_counts else 0,
                "verifying_runs": status_counts.get("VERIFYING", 0)
                if status_counts
                else 0,
                "status_counts": status_counts if status_counts else {},
            }
            runs_data.append(run_data)

            # Cache the run data (without task_groups for now - they'll be loaded and cached separately)
            # We can always cache metadata-level info since it doesn't change
            logging.info(f"Caching longcut run metadata: {benchmark_dir_name}")
            runs_cache[cache_key] = run_data

    except Exception as e:
        logging.error(f"Error listing longcut runs: {e}\n{traceback.format_exc()}")

    elapsed = time.time() - start_time
    logging.info(
        f"Longcut listing completed in {elapsed:.2f} seconds, returned {len(runs_data)} benchmarks"
    )

    return runs_data


async def fetch_test_data_by_id(task_ids: str | list[str]) -> dict | dict[str, dict]:
    """
    Fetch complete test data for given task ID(s).

    Args:
        task_ids: Single task ID or list of task IDs to look up

    Returns:
        If single string input: Dict containing test data for that task
        If list input: Dict mapping task_id -> test data dict

        Test data dict contains:
        - user_query: The main user query/prompt
        - initial_file: Path to initial Excel file
        - supplementary_files: List of supplementary file paths
        - golden_file: Path to golden/reference file
        - golden_query: Golden validation query
        - golden_diff: Golden diff data
        - tags: List of tags

    Raises:
        Exception: If task(s) not found or database error
    """
    # Normalize input to list for database query
    if isinstance(task_ids, str):
        task_ids = [task_ids]
        return_single = True
    else:
        task_ids = task_ids
        return_single = False

    # Get test case data from database using the same pattern as start_benchmark
    test_cases_map = await db.get_test_cases_by_ids(task_ids)

    if not test_cases_map:
        raise Exception(f"No benchmarks found in database for IDs: {task_ids}")

    # Check for missing benchmarks
    missing_ids = set(task_ids) - set(test_cases_map.keys())
    if missing_ids:
        raise Exception(f"Benchmarks not found in database: {list(missing_ids)}")

    # Extract test data for each benchmark
    def extract_test_data(test_case: dict) -> dict:
        return {
            "user_query": test_case.get("user_query") or "",
            "initial_file": test_case.get("initial_file") or None,
            "supplementary_files": test_case.get("supplementary_files") or [],
            "golden_file": test_case.get("reference_file")
            or None,  # reference_file is the golden file
            "golden_query": test_case.get("golden_query") or None,
            "golden_diff": test_case.get("golden_diff") or None,
            "tags": test_case.get("tags") or [],
        }

    # Build result based on input type
    if return_single:
        # Single benchmark ID input - return single dict
        task_id = task_ids[0]
        return extract_test_data(test_cases_map[task_id])
    else:
        # List input - return dict mapping benchmark_id -> test_data
        return {
            task_id: extract_test_data(test_cases_map[task_id]) for task_id in task_ids
        }


@benchmark_router.get("/runs")
async def list_benchmark_runs(hours: int = 48, include_longcut: bool = True):
    """List benchmark runs from the last N hours (default 48)"""
    try:
        logging.info(f"Listing benchmark runs from the last {hours} hours")

        # Clean up cache entries older than 7 days
        one_week_ago = datetime.now(timezone.utc) - timedelta(days=7)
        for key in list(runs_cache.keys()):
            if key.startswith("run:"):
                run_id = key[4:]  # Remove "run:" prefix
                run_timestamp = parse_run_timestamp(run_id)
                if run_timestamp and run_timestamp < one_week_ago and key in runs_cache:
                    del runs_cache[key]
                    logging.info(f"Removed old cache entry: {run_id}")
            elif key.startswith("longcut:"):
                benchmark_id = key[8:]  # Remove "longcut:" prefix
                _, _, run_timestamp, _ = parse_longcut_folder_name(benchmark_id)
                if run_timestamp and run_timestamp < one_week_ago and key in runs_cache:
                    del runs_cache[key]
                    logging.info(f"Removed old longcut cache entry: {benchmark_id}")
            elif key.startswith("longcut_details:"):
                benchmark_id = key[16:]  # Remove "longcut_details:" prefix
                _, _, run_timestamp, _ = parse_longcut_folder_name(benchmark_id)
                if run_timestamp and run_timestamp < one_week_ago and key in runs_cache:
                    del runs_cache[key]
                    logging.info(
                        f"Removed old longcut details cache entry: {benchmark_id}"
                    )

        # Sort by timestamp - both types should have this field
        def get_sort_key(run):
            timestamp = run.get("timestamp", "")
            # If no timestamp, fallback to run_id or benchmark_id
            if not timestamp:
                if run.get("type") == "longcut":
                    return run.get("benchmark_id", "")
                else:
                    return run.get("run_id", "")
            return timestamp

        if include_longcut:
            all_runs = await list_longcut_runs(hours)
        else:
            all_runs = await list_shortcut_runs(hours)

        all_runs.sort(key=get_sort_key, reverse=True)

        # Try to serialize the response, catching any JSON serialization errors
        try:
            # Ensure all_runs is JSON serializable by converting to JSON and back
            return JSONResponse(status_code=200, content=all_runs)
        except Exception as json_error:
            logging.error(
                f"JSON serialization failed: {json_error}\n{traceback.format_exc()}"
            )
            # Return empty list if serialization fails
            return JSONResponse(
                status_code=500,
                content={
                    "error": "Failed to serialize benchmark runs",
                    "details": str(json_error),
                },
            )

    except Exception as e:
        error_msg = f"Error listing benchmark runs: {str(e)}"
        logging.error(f"{error_msg}\n{traceback.format_exc()}")
        return JSONResponse(
            status_code=500, content={"error": error_msg, "details": str(e)}
        )


@benchmark_router.get("/runs-light")
async def list_benchmark_runs_light(hours: int = 48):
    """
    Lightweight benchmark runs listing using only database queries.

    This endpoint retrieves run data exclusively from the benchmark_runs table,
    avoiding expensive filesystem/GCS operations for much faster performance.

    Args:
        hours: Number of hours back to query (default 48)

    Returns:
        List of benchmark runs compatible with BenchmarkRun and LongcutBenchmarkRunHttp types
    """
    try:
        logging.info(
            f"Listing benchmark runs (lightweight) from the last {hours} hours"
        )

        # Fetch all runs from database
        db_runs = await db.get_all_benchmark_runs(hours=hours)

        # Transform database records to frontend-compatible format
        transformed_runs = []
        for db_run in db_runs:
            benchmark_type = db_run.get("benchmark_type")

            if benchmark_type == "shortcut":
                # Transform to BenchmarkRun format
                transformed_run = {
                    "run_id": db_run.get("run_id", ""),
                    "type": "shortcut",
                    "timestamp": db_run.get("created_at", ""),
                    "target_url": db_run.get("target_url", ""),
                    "pr_link": "",  # Not stored in database
                    "agent_commit_id": db_run.get("agent_commit_id", ""),
                    "total_tasks": db_run.get("total_tasks", 0),
                    "completed_tasks": db_run.get("completed_stage1", 0),
                    "failed_tasks": db_run.get("failed_stage1", 0),
                    "running_tasks": max(
                        0,
                        db_run.get("total_tasks", 0)
                        - db_run.get("completed_stage1", 0)
                        - db_run.get("failed_stage1", 0),
                    ),
                    "verifying_tasks": 0,  # Not tracked in database
                    "tasks": [],  # Tasks not included in lightweight endpoint
                    "metadata": db_run.get("metadata", {}),
                }
            elif benchmark_type == "external":
                # Transform external benchmarks to BenchmarkRun format (same as shortcut)
                # External benchmarks use completed_programmatic instead of completed_stage1
                total_tasks = db_run.get("total_tasks", 0)
                completed_programmatic = db_run.get("completed_programmatic", 0)

                transformed_run = {
                    "run_id": db_run.get("run_id", ""),
                    "type": "external",  # Mark as external type
                    "timestamp": db_run.get("created_at", ""),
                    "target_url": db_run.get("target_url", ""),
                    "pr_link": "",
                    "agent_commit_id": db_run.get("agent_commit_id", ""),
                    "total_tasks": total_tasks,
                    "completed_tasks": completed_programmatic,  # Use programmatic counter
                    "failed_tasks": 0,  # External benchmarks don't track failures separately
                    "running_tasks": max(0, total_tasks - completed_programmatic),
                    "verifying_tasks": 0,
                    "tasks": [],
                    "metadata": db_run.get("metadata", {}),
                }
                logging.info(
                    f"External run {db_run.get('run_id')}: {completed_programmatic}/{total_tasks} tasks complete"
                )
            else:  # longcut
                # Transform to LongcutBenchmarkRunHttp format
                transformed_run = {
                    "benchmark_id": db_run.get("run_id", ""),
                    "type": "longcut",
                    "timestamp": db_run.get("created_at", ""),
                    "modal_url": "",
                    "api_url": db_run.get("api_url", "https://automation.shortcut.ai"),
                    "target_url": db_run.get("target_url", ""),
                    "total_runs": db_run.get("total_tasks", 0),
                    "total_vals": db_run.get("completed_stage1", 0)
                    * db_run.get("expected_verifications_per_task", 0),
                    "completed_runs": db_run.get("completed_stage1", 0),
                    "failed_runs": db_run.get("failed_stage1", 0),
                    "running_runs": max(
                        0,
                        db_run.get("total_tasks", 0)
                        - db_run.get("completed_stage1", 0)
                        - db_run.get("failed_stage1", 0),
                    ),
                    "verifying_runs": 0,  # Not tracked in database
                    "status_counts": {
                        "SUCCESS": db_run.get("completed_stage1", 0),
                        "FAILED": db_run.get("failed_stage1", 0),
                        "RUNNING": max(
                            0,
                            db_run.get("total_tasks", 0)
                            - db_run.get("completed_stage1", 0)
                            - db_run.get("failed_stage1", 0),
                        ),
                    },
                    "metadata": db_run.get("metadata", {}),
                }

            transformed_runs.append(transformed_run)

        logging.info(
            f"Retrieved {len(transformed_runs)} runs from database "
            f"({sum(1 for r in transformed_runs if r.get('type') == 'shortcut')} shortcut, "
            f"{sum(1 for r in transformed_runs if r.get('type') == 'external')} external, "
            f"{sum(1 for r in transformed_runs if r.get('type') == 'longcut')} longcut)"
        )

        return JSONResponse(status_code=200, content=transformed_runs)

    except Exception as e:
        error_msg = f"Error listing benchmark runs (lightweight): {str(e)}"
        logging.error(f"{error_msg}\\n{traceback.format_exc()}")
        return JSONResponse(
            status_code=500, content={"error": error_msg, "details": str(e)}
        )


@benchmark_router.get("/runs/{run_id}/status")
async def get_benchmark_status(run_id: str):
    """
    Get completion status for a benchmark run.

    Returns real-time progress including:
    - Total tasks and completion counts
    - Expected vs completed verifications/programmatic runs
    - Overall completion status
    """
    try:
        status = await db.get_benchmark_run_status(run_id)
        if not status:
            return JSONResponse(
                status_code=404, content={"error": f"Benchmark run {run_id} not found"}
            )

        return JSONResponse(status_code=200, content=status)
    except Exception as e:
        logging.error(f"Error fetching benchmark status: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to fetch benchmark status: {str(e)}"},
        )


@benchmark_router.get("/runs/{run_id}/programmatic-scores")
async def get_programmatic_scores(run_id: str):
    """Get programmatic verification scores for a specific benchmark run"""
    try:
        # Get programmatic scores from database
        scores = await db.get_programmatic_scores(run_id=run_id)

        return JSONResponse(
            status_code=200,
            content={
                "run_id": run_id,
                "programmatic_scores": scores,
                "count": len(scores),
            },
        )
    except Exception as e:
        logging.error(f"Error fetching programmatic scores: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to fetch programmatic scores: {str(e)}"},
        )


@benchmark_router.get("/runs/{run_id}/agentic-analyses")
async def get_agentic_analyses(run_id: str):
    """Get agentic analyses for a specific benchmark run"""
    try:
        # Get agentic analyses using Ocean SDK
        analyses_data = []
        with Ocean() as ocean:
            analyses = ocean.analyses.get_all_by_benchmark_run(benchmark_run_id=run_id)

            # Convert to dict format for JSON response
            analyses_data = [analysis.model_dump() for analysis in analyses]

        return JSONResponse(
            status_code=200,
            content={
                "run_id": run_id,
                "agentic_analyses": analyses_data,
                "count": len(analyses_data),
            },
        )
    except Exception as e:
        logging.error(f"Error fetching agentic analyses: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to fetch agentic analyses: {str(e)}"},
        )


@benchmark_router.get("/runs/{benchmark_id}/longcut-details")
async def get_longcut_benchmark_details(benchmark_id: str):
    """Get detailed task_groups data for a specific longcut benchmark run

    Args:
        benchmark_id: The longcut benchmark ID
    """
    # Check cache first
    cache_key = f"longcut_details:{benchmark_id}"
    cached_details = runs_cache.get(cache_key)

    # if cached_details:
    #     logging.info(f"Using cached longcut details: {benchmark_id}")
    #     return JSONResponse(
    #         status_code=200,
    #         content=cached_details
    #     )

    logging.info(f"Loading longcut details from GCS: {benchmark_id}")

    # Initialize GCS client
    PROJECT_ID = "shortcut-466606"
    BUCKET_NAME = "shortcut_bg_task"
    PREFIX = f"benchmark_runs/{benchmark_id}/"

    try:
        gcs_client = storage.Client()
        bucket = gcs_client.bucket(BUCKET_NAME)
    except Exception as e:
        logging.error(f"Failed to initialize GCS client: {e}")
        return JSONResponse(
            status_code=500, content={"error": "Failed to connect to storage service"}
        )

    logging.info("Initialized bucket")

    # Check if benchmark exists by checking for metadata
    metadata_blob_path = f"benchmark_runs/{benchmark_id}/metadata.json"
    metadata_blob = bucket.blob(metadata_blob_path)

    if not metadata_blob.exists():
        return JSONResponse(
            status_code=404, content={"error": f"Benchmark {benchmark_id} not found"}
        )

    # Load metadata
    metadata = {}
    try:
        metadata_content = metadata_blob.download_as_text()
        metadata = json.loads(metadata_content)
    except Exception as e:
        logging.error(f"Failed to load metadata for {benchmark_id}: {e}")

    # Build full task_groups with all details (same logic as before)
    task_groups = []

    logging.info(f"Getting programmatic scores for {benchmark_id}")

    prog_scores = await db.get_programmatic_scores(run_id=benchmark_id)

    def extract_run_id(prog_score: dict) -> str:
        return prog_score["metadata"]["output_file"].split("/")[-2]

    prog_score_map = {
        extract_run_id(prog_score): prog_score for prog_score in prog_scores
    }

    logging.info(f"Getting all blobs under {benchmark_id}")

    try:
        # Get all blobs under this benchmark to build directory structure
        # This single API call gets ALL files/paths under the benchmark
        all_blobs = list(bucket.list_blobs(prefix=PREFIX, max_results=10000))

        # Build a hierarchical structure from blob paths
        # Structure: benchmark_runs/{benchmark_id}/{task_id}/{run_id}/{files...}
        task_structure = {}

        for blob in all_blobs:
            # Parse the path
            path_parts = blob.name.split("/")
            if len(path_parts) >= 3:  # At least benchmark_runs/benchmark/task/
                task_id = path_parts[2] if len(path_parts) > 2 else None
                run_id = path_parts[3] if len(path_parts) > 3 else None

                if task_id:
                    if task_id not in task_structure:
                        task_structure[task_id] = {"runs": {}, "files": set()}

                    if run_id and len(path_parts) > 4:
                        if run_id not in task_structure[task_id]["runs"]:
                            task_structure[task_id]["runs"][run_id] = {
                                "files": set(),
                                "verifications": set(),
                            }

                        # Determine if this is a verification directory or a run file
                        if len(path_parts) > 5:  # Has subdirectory under run
                            vf_id = path_parts[4]
                            task_structure[task_id]["runs"][run_id][
                                "verifications"
                            ].add(vf_id)
                        else:
                            # Direct file under run
                            filename = path_parts[4]
                            task_structure[task_id]["runs"][run_id]["files"].add(
                                filename
                            )

        task_dirs = list(task_structure.keys())

        # Process tasks in parallel using ThreadPoolExecutor
        def process_single_task(task_id):
            """Process a single task - fetches metadata from GCS"""
            if task_id not in task_structure:
                return None

            runs_summary = []

            try:
                # Process each run under this task
                for run_id, run_data in task_structure[task_id]["runs"].items():
                    _, run_desc, run_timestamp, run_index = parse_longcut_folder_name(
                        run_id
                    )
                    if run_desc != "run":
                        continue

                    # Load run metadata from GCS
                    run_metadata = {}
                    run_metadata_path = f"{PREFIX}{task_id}/{run_id}/metadata.json"
                    try:
                        metadata_blob = bucket.blob(run_metadata_path)
                        if metadata_blob.exists():
                            run_metadata = json.loads(metadata_blob.download_as_text())
                    except Exception as e:
                        logging.debug(f"Could not load metadata for run {run_id}: {e}")

                    # Quick check for run state based on files present
                    has_output = "output.xlsx" in run_data["files"]
                    has_metadata = "metadata.json" in run_data["files"]
                    has_run_json = "run.json" in run_data["files"]

                    if has_output and has_metadata:
                        run_state = "SUCCESS"
                    elif has_metadata and not has_output:
                        run_state = "FAILED"
                    else:
                        run_state = "RUNNING"

                    # Check for programmatic scores
                    if run_id in prog_score_map:
                        prog_score = prog_score_map[run_id]
                        vfs_summary = []
                        vfs_summary.append(
                            {
                                "timestamp": "",
                                "modal_url": "",
                                "state": "SUCCESS"
                                if prog_score.get("score", None) is not None
                                and prog_score.get("score", None) >= 0
                                else "FAILED",
                                "verify_id": f"{run_id}_programmatic",
                                "verify_index": 0,
                                "output_file": "",
                                "metadata_file": "",
                                "score": prog_score.get("score", None),
                                "reason": "",
                                "share_link": "",
                                "programmatic": "true",
                            }
                        )
                    else:
                        vfs_summary = []
                        try:
                            # Process verification directories from run_data
                            for vf_id in run_data["verifications"]:
                                _, vf_desc, _, _ = parse_longcut_folder_name(vf_id)

                                if vf_desc not in ["vf", "verify", "verification"]:
                                    continue

                                # Load verification metadata from GCS
                                vf_metadata = {}
                                vf_metadata_path = (
                                    f"{PREFIX}{task_id}/{run_id}/{vf_id}/metadata.json"
                                )
                                try:
                                    vf_metadata_blob = bucket.blob(vf_metadata_path)
                                    if vf_metadata_blob.exists():
                                        vf_metadata = json.loads(
                                            vf_metadata_blob.download_as_text()
                                        )
                                except Exception as e:
                                    logging.debug(
                                        f"Could not load verification metadata: {e}"
                                    )

                                # Load verification result for share link
                                vf_share_link = ""
                                vf_result_path = (
                                    f"{PREFIX}{task_id}/{run_id}/{vf_id}/result.json"
                                )
                                try:
                                    vf_result_blob = bucket.blob(vf_result_path)
                                    if vf_result_blob.exists():
                                        vf_result = json.loads(
                                            vf_result_blob.download_as_text()
                                        )
                                        vf_share_link = vf_result.get("share_link", "")
                                except Exception as e:
                                    logging.debug(
                                        f"Could not load verification result: {e}"
                                    )

                                vfs_summary.append(
                                    {
                                        "timestamp": "",
                                        "modal_url": vf_metadata.get("modal_url", ""),
                                        "state": "SUCCESS"
                                        if vf_metadata.get("score", None) is not None
                                        and vf_metadata.get("score", None) >= 0
                                        else "FAILED",
                                        "verify_id": str(vf_id),
                                        "verify_index": 0,
                                        "output_file": "",
                                        "metadata_file": "",
                                        "score": vf_metadata.get("score", None),
                                        "reason": "",
                                        "share_link": vf_share_link,
                                        "programmatic": "false",
                                    }
                                )
                        except Exception as e:
                            logging.error(f"Error building vf summary: {e}")
                            pass
                    print(vfs_summary)
                    runs_summary.append(
                        {
                            "timestamp": run_timestamp.isoformat()
                            if run_timestamp
                            else "",
                            "modal_url": run_metadata.get("modal_url", ""),
                            "state": run_state,
                            "run_id": str(run_id),
                            "run_index": run_index if run_index is not None else 0,
                            "output_file": f"/benchmark_runs/{benchmark_id}/{task_id}/{run_id}/output.xlsx",
                            "metadata_file": run_metadata_path,
                            "total_vfs": len(vfs_summary),
                            "vfs": vfs_summary,
                        }
                    )
            except Exception as e:
                logging.error(f"Error building run summary for task {task_id}: {e}")
                pass

            if runs_summary:
                # Parse timestamp from first run
                timestamp = None
                if runs_summary[0]["timestamp"]:
                    try:
                        timestamp = datetime.fromisoformat(runs_summary[0]["timestamp"])
                    except:
                        pass

                return {
                    "timestamp": timestamp.isoformat() if timestamp else "",
                    "modal_url": "",
                    "task_id": task_id,
                    "total_runs": len(runs_summary),
                    "total_vals": sum(len(r["vfs"]) for r in runs_summary),
                    "runs": runs_summary,
                }
            return None

        # Execute parallel processing with ThreadPoolExecutor
        max_workers = min(len(task_dirs), os.cpu_count() * 2 if os.cpu_count() else 8)
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_task = {
                executor.submit(process_single_task, task_id): task_id
                for task_id in task_dirs
            }

            for future in as_completed(future_to_task):
                task_dir = future_to_task[future]
                try:
                    result = future.result()
                    if result:
                        task_groups.append(result)
                except Exception as exc:
                    logging.error(f"Task {task_dir} generated exception: {exc}")
    except Exception as e:
        logging.error(f"Error building task groups: {e}\n{traceback.format_exc()}")
        return JSONResponse(
            status_code=500, content={"error": f"Failed to load task groups: {str(e)}"}
        )

    # Prepare response
    response_data = {
        "benchmark_id": benchmark_id,
        "task_groups": task_groups,
    }

    # Cache the details only if all runs are completed (no RUNNING state)
    # Check if any runs are still running
    has_running_runs = False
    for task_group in task_groups:
        for run in task_group.get("runs", []):
            if run.get("state") == "RUNNING":
                has_running_runs = True
                break
            # Also check if any verifications are running
            for vf in run.get("vfs", []):
                if vf.get("state") == "RUNNING":
                    has_running_runs = True
                    break
        if has_running_runs:
            break

    print(response_data)

    if not has_running_runs and len(task_groups) > 0:
        logging.info(f"Caching longcut details: {benchmark_id}")
        runs_cache[cache_key] = response_data

    return JSONResponse(status_code=200, content=response_data)


@benchmark_router.get("/runs/{run_id}")
async def get_benchmark_run(
    run_id: str, include_metadata: bool = False, bypass_cache: bool = False
):
    """Get status and results for a specific benchmark run

    Args:
        run_id: The benchmark run ID
        include_metadata: If True, include full conversation history (skips cache, can be large!)
    """

    # Check if this is an external benchmark first
    status = await db.get_benchmark_run_status(run_id)

    if status and status.get("benchmark_type") == "external":
        # Handle external benchmarks - build task data from database
        programmatic_scores = await db.get_programmatic_scores(run_id=run_id)

        # Group scores by task_id to create task entries
        tasks_map = {}
        for score in programmatic_scores:
            task_id = score.get("task_id") or score.get("original_task_id")
            if task_id not in tasks_map:
                tasks_map[task_id] = {
                    "task_id": task_id,
                    "status": "completed",
                    "success": score["score"] >= 5.0,
                    "output_file": None,
                    "total_time_ms": score.get("execution_time_ms", 0),
                    "error": None,
                    "video_file": None,
                    "share_link": score.get("metadata", {}).get(
                        "details_share_link", ""
                    ),
                    "modal_url": None,
                    "result_json_path": None,
                    "console_errors": [],
                    "num_verification_runs": 0,
                    "verification_results": [],  # External benchmarks don't have verification results
                }
            # Store programmatic score data in a format compatible with the UI
            # This is not added to tasks_map directly but can be fetched via /programmatic-scores endpoint

        tasks = list(tasks_map.values())

        # Calculate task counts
        # For external benchmarks, completed_programmatic tracks how many verifications have been done
        completed_programmatic = status.get("completed_programmatic", 0)
        total_tasks = status.get("total_tasks", 0)
        # A task is complete when we have programmatic scores for it
        completed_tasks = len(tasks)
        running_tasks = max(0, total_tasks - completed_tasks)
        failed_tasks = 0  # External benchmarks don't track failures separately

        run_info = {
            "run_id": run_id,
            "type": "external",  # Add type field for frontend
            "benchmark_type": "external",
            "benchmark_name": status.get("metadata", {}).get(
                "benchmark_name", "External Benchmark"
            ),
            "target_url": status.get("target_url", ""),
            "pr_link": "",
            "agent_commit_id": status.get("agent_commit_id", ""),
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "failed_tasks": failed_tasks,
            "running_tasks": running_tasks,
            "verifying_tasks": 0,
            "tasks": tasks,
            "metadata": status.get("metadata", {}),
        }

        return JSONResponse(content=run_info)

    # For shortcut/longcut benchmarks, use filesystem
    run_dir = f"/data/task/{run_id}"

    # Check if run directory exists
    if not os.path.exists(run_dir):
        return JSONResponse(
            status_code=404, content={"error": f"Run {run_id} not found"}
        )

    # Skip cache if conversation parts are requested (would be too large to cache) or if bypass_cache is True
    cache_key = f"run:{run_id}"

    if not include_metadata and not bypass_cache:
        # Check cache first
        cached_run = runs_cache.get(cache_key)

        if cached_run:
            logging.info(f"Using cached run: {run_id}")
            return JSONResponse(content=cached_run)

    # Load from filesystem
    logging.info(
        f"Loading run from filesystem: {run_id} (include_metadata={include_metadata}, bypass_cache={bypass_cache})"
    )
    metadata = await load_run_metadata(run_dir)
    tasks = await load_run_tasks(run_dir, include_metadata=include_metadata)

    # Get database metadata to include username
    db_status = await db.get_benchmark_run_status(run_id)
    db_metadata = db_status.get("metadata", {}) if db_status else {}

    run_info = {
        "run_id": run_id,
        "target_url": metadata.target_url if metadata else "",
        "pr_link": metadata.pr_link if metadata else "",
        "agent_commit_id": metadata.agent_commit_id
        if metadata and hasattr(metadata, "agent_commit_id")
        else "",
        "total_tasks": len(tasks),
        "completed_tasks": sum(
            1 for t in tasks if t["status"] == "completed" and t["success"]
        ),
        "failed_tasks": sum(
            1
            for t in tasks
            if t["status"] in ["error", "completed"] and not t.get("success", False)
        ),
        "running_tasks": sum(1 for t in tasks if t["status"] == "running"),
        "verifying_tasks": sum(1 for t in tasks if t["status"] == "verifying"),
        "tasks": tasks,
        "metadata": db_metadata,
    }

    return JSONResponse(content=run_info)


@benchmark_router.post("/start-longcut")
async def start_longcut(
    request: StartLongcutBenchmarkRequest, authorization: Optional[str] = Header(None)
):
    """Start a longcut benchmark"""
    import traceback

    try:
        # Debug logging
        logging.info(
            f"Received longcut request - task_type: {request.task_type}, tasks: {request.tasks}, vals: {request.vals}"
        )

        # Validation checks
        if not request.tasks or len(request.tasks) == 0:
            return JSONResponse(
                status_code=400,
                content={
                    "error": "No benchmarks provided. Must specify at least one benchmark."
                },
            )

        # Parse benchmark keys based on benchmark_type
        tasks_to_run = {}
        vals_to_run = {}
        all_test_data = {}

        if request.task_type == "name":
            # Direct task IDs provided - validate and collect
            for task_key, repeat_count in request.tasks.items():
                if not isinstance(repeat_count, int) or repeat_count < 1:
                    return JSONResponse(
                        status_code=400,
                        content={
                            "error": f"Invalid repeat count for '{task_key}': {repeat_count}. Must be a positive integer."
                        },
                    )
                max_repeat_count = 100 if request.large else 10
                if repeat_count > max_repeat_count:
                    return JSONResponse(
                        status_code=400,
                        content={
                            "error": f"Repeat count too high for '{task_key}': {repeat_count}. Maximum is {max_repeat_count} for this request."
                        },
                    )
                if not task_key.strip():
                    return JSONResponse(
                        status_code=400,
                        content={
                            "error": "Empty task key found. All task keys must be non-empty strings."
                        },
                    )
                tasks_to_run[task_key] = repeat_count
                vals_to_run[task_key] = request.vals.get(task_key, 1)

            # Fetch test data for name-based tasks
            try:
                test_data_dict = await fetch_test_data_by_id(list(tasks_to_run.keys()))
                all_test_data = test_data_dict
            except Exception as e:
                return JSONResponse(
                    status_code=400,
                    content={"error": f"Failed to fetch test data: {str(e)}"},
                )

        elif request.task_type == "tag":
            logging.info(f"Processing tag-based tasks: {request.tasks}")
            # Tags provided - fetch test cases directly (saves a DB call!)
            for tag_key, repeat_count in request.tasks.items():
                if not isinstance(repeat_count, int) or repeat_count < 1:
                    return JSONResponse(
                        status_code=400,
                        content={
                            "error": f"Invalid repeat count for tag '{tag_key}': {repeat_count}. Must be a positive integer."
                        },
                    )
                max_repeat_count = 100 if request.large else 10
                if repeat_count > max_repeat_count:
                    return JSONResponse(
                        status_code=400,
                        content={
                            "error": f"Repeat count too high for tag '{tag_key}': {repeat_count}. Maximum is {max_repeat_count} for this request."
                        },
                    )

                # Split comma-separated tags and fetch test cases directly
                tags = [t.strip() for t in tag_key.split(",") if t.strip()]
                if not tags:
                    return JSONResponse(
                        status_code=400,
                        content={"error": f"Empty tag list found: '{tag_key}'"},
                    )

                # Get test cases directly - this already contains all the data we need!
                try:
                    matching_tests = await db.get_test_cases_paginated(
                        tags=tags, page_size=10000
                    )
                except Exception as e:
                    logging.error(f"Database error fetching tags {tags}: {str(e)}")
                    return JSONResponse(
                        status_code=500,
                        content={
                            "error": f"Failed to fetch test cases for tags {tags}: {str(e)}"
                        },
                    )
                if not matching_tests:
                    logging.warning(f"No tasks found matching all tags: {tags}")
                    continue

                # Process each matching test case
                for test_case in matching_tests:
                    task_id = test_case["task_id"]

                    # Add to run list with max repeat count
                    tasks_to_run[task_id] = max(
                        tasks_to_run.get(task_id, 1), repeat_count
                    )

                    vals_to_run[task_id] = request.vals.get(tag_key, 1)

                    # Extract and store test data (avoid duplicate DB call!)
                    all_test_data[task_id] = {
                        "user_query": test_case.get("user_query") or "",
                        "initial_file": test_case.get("initial_file") or None,
                        "supplementary_files": test_case.get("supplementary_files")
                        or [],
                        "golden_file": test_case.get("reference_file") or None,
                        "golden_query": test_case.get("golden_query") or None,
                        "golden_diff": test_case.get("golden_diff") or None,
                        "tags": test_case.get("tags") or [],
                    }
        else:
            return JSONResponse(
                status_code=400,
                content={
                    "error": f"Invalid task_type: {request.task_type}. Must be 'name' or 'tag'."
                },
            )

        if not tasks_to_run:
            return JSONResponse(
                status_code=400,
                content={"error": "No valid tasks to run after processing request."},
            )

        # Validate total runs to prevent system overload
        # Calculate actual computational load: each task run spawns (1 + num_verifications) operations
        total_runs = sum(
            repeat_count * (1 + vals_to_run.get(task_id, 0))
            for task_id, repeat_count in tasks_to_run.items()
        )
        max_total_runs = 10000 if request.large else 1000
        if total_runs > max_total_runs:
            return JSONResponse(
                status_code=400,
                content={
                    "error": f"Too many total runs requested ({total_runs}). Maximum is {max_total_runs} for this request."
                },
            )

        logging.info(f"Successfully processed request - tasks_to_run: {tasks_to_run}")
    except Exception as e:
        logging.error(
            f"Unhandled exception in start_longcut task retrieval: {str(e)}\n{traceback.format_exc()}"
        )
        return JSONResponse(
            status_code=400, content={"error": f"Internal server error: {str(e)}"}
        )

    # Generate unique task ID for this group of tasks
    now = request.timestamp
    benchmark_id = f"{uuid.uuid4().hex[:8]}_longcut_{now.strftime('%Y%m%d_%H%M%S')}"

    # Create task directory and serialize StartLongcutBenchmarkRequest as metadata
    benchmark_dir = f"/data/benchmark_runs/{benchmark_id}"
    os.makedirs(benchmark_dir, exist_ok=True)

    # Save metadata with git commit ID
    metadata = request.model_dump()

    with open(f"{benchmark_dir}/metadata.json", "w") as f:
        json.dump(metadata, f, indent=2, default=str)

    # Spawn workers for each benchmark and each repeat
    runner = modal.Function.from_name(SHORTCUT_RUNNER_APP_NAME, "run_longcut")
    spawned_runs = []
    failed_spawns = []

    for task_id, repeat_count in tasks_to_run.items():
        test_data = all_test_data[task_id]

        # Extract benchmark_id from task_id similar to start_benchmark
        # task_id in database is the benchmark_id we use
        current_task_id = task_id  # Already is the task_id from DB

        for run_index in range(repeat_count):
            # Generate unique run_id for this specific benchmark run
            run_id = f"{uuid.uuid4().hex[:8]}_run_{now.strftime('%Y%m%d_%H%M%S')}_{run_index}"

            # Create run directory
            run_dir = f"{benchmark_dir}/{task_id}/{run_id}"
            os.makedirs(run_dir, exist_ok=True)

            # Prepare file paths
            supplementary_filenames = [
                os.path.basename(file_path)
                for file_path in (test_data["supplementary_files"] or [])
            ]
            golden_filename = (
                f"/data/benchmarks{test_data['golden_file']}"
                if test_data["golden_file"]
                else None
            )
            initial_filename = os.path.basename(
                test_data["initial_file"] or "initial.xlsx"
            )

            turns = [
                LongcutPrompt(
                    user=test_data["user_query"], files=supplementary_filenames
                )
            ]

            vals = vals_to_run.get(current_task_id, 1)

            # Create LongcutRunDefinition for this specific run
            run_definition = LongcutRunDefinition(
                timestamp=now,
                turns=turns,
                benchmark_id=benchmark_id,  # The batch job ID
                task_id=current_task_id,  # The actual task from database
                run_id=run_id,
                run_index=run_index,
                initial_sheet=initial_filename,
                num_verification_runs=vals if test_data["golden_file"] else 0,
                tags=test_data["tags"],
                golden_file=golden_filename,
                golden_query=test_data["golden_query"],
                golden_diff=test_data["golden_diff"],
                api_url=request.api_url,
                programmatic_only=request.programmatic_only,  # Pass programmatic_only from request
            )

            try:
                # Spawn the worker for this run
                runner.spawn(run_definition)
                spawned_runs.append(
                    {
                        "benchmark_id": current_task_id,
                        "run_id": run_id,
                        "run_index": run_index + 1,
                        "total_runs": repeat_count,
                    }
                )
            except Exception as e:
                failed_spawns.append(
                    {"benchmark_id": current_task_id, "run_id": run_id, "error": str(e)}
                )
                logging.error(
                    f"Failed to spawn run {run_id} for benchmark {current_task_id}: {e}"
                )

    # Create benchmark run tracking record in database
    total_tasks = len(spawned_runs)
    tasks_with_golden = sum(
        1 for tid in tasks_to_run.keys() if all_test_data[tid]["golden_file"]
    )
    # For longcut, vals_to_run has different counts per task, so we take max
    max_vals = max(vals_to_run.values()) if vals_to_run else 0
    expected_prog_per_task = 1 if tasks_with_golden > 0 else 0

    # Extract username from authorization header
    username = extract_user_from_auth_header(authorization)

    # Prepare metadata with username
    run_metadata = {"tasks": list(tasks_to_run.keys())}
    if username:
        run_metadata["username"] = username

    await db.create_benchmark_run(
        run_id=benchmark_id,
        benchmark_type="longcut",
        total_tasks=total_tasks,
        expected_verifications_per_task=max_vals,
        expected_programmatic_per_task=expected_prog_per_task,
        api_url=request.api_url,
        metadata=run_metadata,
    )

    # Build response
    response_data = {
        "message": f"Started longcut benchmark {benchmark_id}",
        "task_id": benchmark_id,
        "total_benchmarks": len(tasks_to_run),
        "total_runs": len(spawned_runs),
        "spawned_runs": spawned_runs,
    }

    if failed_spawns:
        response_data["failed_spawns"] = failed_spawns
        response_data["warning"] = f"{len(failed_spawns)} runs failed to spawn"

    return JSONResponse(status_code=200, content=response_data)


@benchmark_router.post("/start-benchmark")
async def start_benchmark(
    request: StartBenchmarkRequest, authorization: Optional[str] = Header(None)
):
    """Start a benchmark run with selected test IDs, by tags, or reverify existing run"""

    # Generate unique request ID with UTC time
    utc_now = datetime.now(timezone.utc)
    request_id = f"benchmark_{utc_now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    request.created_at = utc_now
    # Handle reverification case BEFORE saving metadata
    if request.existing_run_id:
        # Validate existing run exists
        existing_run_dir = f"/data/task/{request.existing_run_id}"
        if not os.path.exists(existing_run_dir):
            return JSONResponse(
                status_code=404,
                content={"error": f"Existing run {request.existing_run_id} not found"},
            )

        # Load metadata from existing run to get the original test configuration
        try:
            with open(f"{existing_run_dir}/metadata.json", "r") as f:
                existing_metadata = StartBenchmarkRequest.model_validate_json(f.read())

            # Use the same tests and configuration from the existing run
            if existing_metadata.tests:
                tests_to_run = existing_metadata.tests
            elif existing_metadata.tags:
                # Re-fetch tests by tags from the original run
                matching_tests = await db.get_test_cases_paginated(
                    tags=existing_metadata.tags,
                    page_size=10000,
                )
                tests_to_run = {
                    test["task_id"]: existing_metadata.repeat_count
                    for test in matching_tests
                }
            else:
                return JSONResponse(
                    status_code=400,
                    content={
                        "error": f"Could not determine tests from existing run {request.existing_run_id}"
                    },
                )

            # Use original num_verification_runs and programmatic_only - UPDATE BEFORE SAVING METADATA
            request.num_verification_runs = existing_metadata.num_verification_runs
            request.programmatic_only = (
                existing_metadata.programmatic_only
                if hasattr(existing_metadata, "programmatic_only")
                else False
            )

            logging.info(
                f"Reverifying {len(tests_to_run)} tests from run {request.existing_run_id} with {request.num_verification_runs} verification runs (programmatic_only={request.programmatic_only})"
            )

        except Exception as e:
            return JSONResponse(
                status_code=400,
                content={
                    "error": f"Could not load metadata from existing run: {str(e)}"
                },
            )

    # Create run directory and store metadata (AFTER reverify metadata is updated)
    run_dir = f"/data/task/{request_id}"
    os.makedirs(run_dir, exist_ok=True)

    # Save metadata with correct num_verification_runs and git commit ID
    metadata = request.model_dump()

    with open(f"{run_dir}/metadata.json", "w") as f:
        json.dump(metadata, f, indent=2, default=str)

    # Calculate expected counts for database tracking
    # Note: We'll update this after spawning to get accurate total_tasks
    tasks_with_golden = 0

    # Continue with normal path if not reverifying
    if not request.existing_run_id:
        # Determine which tests to run (normal path)
        if request.tests:
            # Use explicitly provided tests
            tests_to_run = request.tests
        else:
            # Fetch tests by tags
            matching_tests = await db.get_test_cases_paginated(
                tags=request.tags,
                page_size=10000,
            )

            if not matching_tests:
                return JSONResponse(
                    status_code=400,
                    content={"error": f"No test cases found with tags {request.tags}"},
                )

            # Convert to dict with repeat_count for each test
            tests_to_run = {
                test["task_id"]: request.repeat_count for test in matching_tests
            }

            logging.info(
                f"Found {len(tests_to_run)} tests matching tags {request.tags}"
            )

    # Get all needed test cases in one query
    test_ids = list(tests_to_run.keys())
    test_cases_map = await db.get_test_cases_by_ids(test_ids)

    if not test_cases_map:
        return JSONResponse(
            status_code=500,
            content={"error": "No test cases found in database"},
        )

    # Validate repeat counts
    for test_id, repeat_count in tests_to_run.items():
        if not request.large and (repeat_count < 1 or repeat_count > 10):
            return JSONResponse(
                status_code=400,
                content={
                    "error": f"Invalid repeat count for {test_id}: {repeat_count}. Must be between 1 and 10. Use large=True to override."
                },
            )

    # Validate total runs to prevent excessive spawning
    total_runs = sum(tests_to_run.values())
    max_runs = 10000 if request.large else 1000
    if total_runs > max_runs:
        return JSONResponse(
            status_code=400,
            content={
                "error": f"Too many total runs requested ({total_runs}). Maximum is {max_runs}."
            },
        )

    # Get the Modal function
    runner = modal.Function.from_name(SHORTCUT_RUNNER_APP_NAME, "run_shortcut")

    # Process each selected test with repeat count
    spawned = []
    failed = []

    for test_id, repeat_count in tests_to_run.items():
        test_data = test_cases_map.get(test_id)
        if not test_data:
            failed.append({"test_id": test_id, "error": "Test case not found"})
            continue

        # Check if golden_diff is missing and both files exist
        if (
            not test_data.get("golden_diff")
            and test_data.get("initial_file")
            and test_data.get("reference_file")
        ):
            # Generate golden diff using Modal function
            print(f"Generating golden diff for test '{test_id}'")
            try:
                raise Exception(
                    "On the fly golden diff generation is not currently supported"
                )
                modal_func = modal.Function.from_name(
                    SHORTCUT_RUNNER_APP_NAME, "process_golden_diff_for_task"
                )
                result = modal_func.remote(test_id)

                if result.get("success") and result.get("golden_diff"):
                    test_data["golden_diff"] = result["golden_diff"]
                    logging.info(
                        f"Generated missing golden diff for test '{test_id}': {result['golden_diff']}"
                    )
                else:
                    logging.warning(
                        f"Failed to generate golden diff for test '{test_id}': {result.get('error')}"
                    )
            except Exception as e:
                logging.error(f"Error generating golden diff for test '{test_id}': {e}")

        # Spawn N instances of the same test
        for run_index in range(repeat_count):
            # Create unique task_id for each run
            unique_task_id = f"{test_data['task_id']}_run_{run_index + 1}"

            task_def = TaskDefinition(
                request_id=request_id,
                original_task_id=test_data["task_id"],
                task_description=test_data["user_query"],
                task_id=unique_task_id,
                trial_number=run_index + 1,
                num_verification_runs=request.num_verification_runs,
                spreadsheet_template_file=f"/data/benchmarks{test_data['initial_file']}"
                if test_data.get("initial_file")
                else "",
                reference_data_files=[
                    f"/data/benchmarks{f}"
                    for f in test_data.get("supplementary_files", [])
                ],
                golden_file=f"/data/benchmarks{test_data['reference_file']}"
                if test_data.get("reference_file")
                else None,
                golden_query=test_data.get("golden_query"),
                golden_diff=test_data.get("golden_diff"),
                model=request.model,
                tags=test_data.get("tags", []),
                verification_script_path=test_data.get("verification_script_path"),
                programmatic_only=request.programmatic_only,
                agent_commit_id=request.agent_commit_id
                if request.agent_commit_id
                else None,
                agent_mode=request.agent_mode,
            )

            try:
                runner.spawn(
                    task_def,
                    url=request.target_url,
                    report_task_function=None,
                    existing_run_id=request.existing_run_id,
                )
                spawned.append(unique_task_id)
            except Exception as e:
                failed.append({"test_id": unique_task_id, "error": str(e)})

    # Create benchmark run tracking record in database
    total_tasks = len(spawned)
    tasks_with_golden = sum(
        1 for tid in tests_to_run.keys() if test_cases_map[tid].get("reference_file")
    )
    expected_prog_per_task = 1 if tasks_with_golden > 0 else 0

    # Extract username from authorization header
    username = extract_user_from_auth_header(authorization)
    print(f"Extracted username: {username}")

    # Prepare metadata with username
    run_metadata = {"tests": list(tests_to_run.keys())}
    if username:
        run_metadata["username"] = username

    await db.create_benchmark_run(
        run_id=request_id,
        benchmark_type="shortcut",
        total_tasks=total_tasks,
        expected_verifications_per_task=request.num_verification_runs,
        expected_programmatic_per_task=expected_prog_per_task,
        target_url=request.target_url,
        agent_commit_id=metadata["agent_commit_id"],
        metadata=run_metadata,
    )

    # Build appropriate response message
    if request.existing_run_id:
        message = f"Started reverification of {len(spawned)} runs from existing run {request.existing_run_id}"
    elif request.tags:
        message = f"Started {len(spawned)} runs for {len(tests_to_run)} tests with tags {request.tags}"
    else:
        message = f"Started {len(spawned)} runs across {len(tests_to_run)} unique tests"

    return JSONResponse(
        content={
            "request_id": request_id,
            "spawned": spawned,
            "failed": failed,
            "total_runs": sum(tests_to_run.values()),
            "message": message,
            "matched_tests": list(tests_to_run.keys()) if request.tags else None,
            "existing_run_id": request.existing_run_id,  # Include for tracking
        }
    )
