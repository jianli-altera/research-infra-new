import asyncio
import json
import logging
import os
import re
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Optional, Tuple

import modal
from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse
from fundamental_ocean import Ocean
from fundamental_ocean.models import BenchmarkRunStatus, ExecutionStatus
from google.cloud import storage

from benchmarking.service.constants import get_shortcut_runner_app_name
from benchmarking.service.database import BenchmarkDatabase
from benchmarking.service.request_models import (
    StartBenchmarkRequest,
    StartLongcutBenchmarkRequest,
)
from benchmarking.service.auth import require_auth, AuthenticationError
from benchmarking.service.utils import (
    compute_average_programmatic_score,
    extract_user_from_auth_header,
    load_run_metadata,
    load_run_tasks,
    runs_cache,
    trigger_kraken_analysis_background,
)
from benchmarking.type.event import (
    LongcutPrompt,
    LongcutRunDefinition,
    TaskDefinition,
)

# Create router instance
# Note: We don't use dependencies=[Depends(require_auth_dependency)] here because
# we need custom error handling. Instead, each endpoint calls require_auth() directly.
benchmark_router = APIRouter()
db = BenchmarkDatabase()  # Add database instance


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
            "uuid": test_case.get(
                "uuid"
            ),  # Capture task version for historical lookups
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


@benchmark_router.get("/runs-light")
async def list_benchmark_runs_light(
    hours: int = 48, authorization: Optional[str] = Header(None)
):
    """
    Lightweight benchmark runs listing using only database queries.

    This endpoint retrieves run data exclusively from the benchmark_runs table,
    avoiding expensive filesystem/GCS operations for much faster performance.

    Args:
        hours: Number of hours back to query (default 48)

    Returns:
        List of benchmark runs compatible with BenchmarkRun and LongcutBenchmarkRunHttp types
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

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
            metadata = db_run.get("metadata", {})
            cancelled_function_ids = metadata.get("cancelled_function_ids", [])
            cancelled_count = len(cancelled_function_ids)

            # Compute average programmatic score from metadata
            average_programmatic_score = compute_average_programmatic_score(metadata)

            if benchmark_type == "shortcut":
                # Transform to BenchmarkRun format
                # Only runs that are not completed or failed are considered cancelled if there are any cancelled functions
                total_tasks = db_run.get("total_tasks", 0)
                completed_tasks = db_run.get("completed_programmatic", 0)
                completed_stage1 = db_run.get("completed_stage1", 0)
                failed_tasks = db_run.get("failed_stage1", 0)
                verifying_tasks = total_tasks - completed_stage1 - failed_tasks

                # Base running count is total minus completed and failed
                base_running = max(
                    0, total_tasks - completed_tasks - failed_tasks - verifying_tasks
                )

                if cancelled_count > 0:
                    running_tasks = 0
                    cancelled_count = max(base_running, verifying_tasks)
                    verifying_tasks = 0
                else:
                    running_tasks = base_running
                    cancelled_count = 0

                transformed_run = {
                    "run_id": db_run.get("run_id", ""),
                    "type": "shortcut",
                    "timestamp": db_run.get("created_at", ""),
                    "target_url": db_run.get("target_url", ""),
                    "pr_link": "",  # Not stored in database
                    "agent_commit_id": db_run.get("agent_commit_id", ""),
                    "total_tasks": total_tasks,
                    "completed_tasks": completed_stage1,
                    "failed_tasks": failed_tasks,
                    "running_tasks": running_tasks,
                    "cancelled_tasks": cancelled_count,
                    "verifying_tasks": verifying_tasks,
                    "tasks": [],  # Tasks not included in lightweight endpoint
                    "metadata": metadata,
                    "average_programmatic_score": average_programmatic_score,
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
                    "average_programmatic_score": average_programmatic_score,
                }
                logging.info(
                    f"External run {db_run.get('run_id')}: {completed_programmatic}/{total_tasks} tasks complete"
                )
            else:  # longcut
                # Transform to LongcutBenchmarkRunHttp format
                # Only runs that are not completed or failed are considered cancelled if there are any cancelled functions
                total_runs = db_run.get("total_tasks", 0)
                completed_runs = db_run.get("completed_programmatic", 0)
                failed_runs = db_run.get("failed_stage1", 0)

                # Calculate verifying runs as those that completed stage1 but not programmatic
                completed_stage1 = db_run.get("completed_stage1", 0)
                verifying_runs = total_runs - completed_stage1 - failed_runs

                # Base running count is total minus completed, failed, and verifying
                base_running = max(
                    0, total_runs - completed_stage1 - failed_runs - verifying_runs
                )

                # Match individual run endpoint logic for cancelled count
                if cancelled_count > 0:
                    running_runs = 0
                    cancelled_count = max(base_running, verifying_runs)
                    verifying_runs = 0
                else:
                    running_runs = base_running
                    cancelled_count = 0
                transformed_run = {
                    "benchmark_id": db_run.get("run_id", ""),
                    "type": "longcut",
                    "timestamp": db_run.get("created_at", ""),
                    "modal_url": "",
                    "api_url": db_run.get("api_url", "https://automation.shortcut.ai"),
                    "target_url": db_run.get("target_url", ""),
                    "total_runs": total_runs,
                    "total_vals": completed_runs
                    * db_run.get("expected_verifications_per_task", 0),
                    "completed_runs": completed_stage1,
                    "failed_runs": failed_runs,
                    "running_runs": running_runs,
                    "cancelled_runs": cancelled_count,
                    "verifying_runs": verifying_runs,
                    "status_counts": {
                        "SUCCESS": completed_runs,
                        "FAILED": failed_runs,
                        "RUNNING": running_runs,
                        "CANCELLED": cancelled_count,
                    },
                    "metadata": metadata,
                    "average_programmatic_score": average_programmatic_score,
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
async def get_benchmark_status(
    run_id: str, authorization: Optional[str] = Header(None)
):
    """
    Get completion status for a benchmark run.

    Returns real-time progress including:
    - Total tasks and completion counts
    - Expected vs completed verifications/programmatic runs
    - Overall completion status
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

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
async def get_programmatic_scores(
    run_id: str, authorization: Optional[str] = Header(None)
):
    """Get programmatic verification scores for a specific benchmark run"""
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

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
async def get_agentic_analyses(
    run_id: str, authorization: Optional[str] = Header(None)
):
    """Get agentic analyses for a specific benchmark run"""
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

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
async def get_longcut_benchmark_details(
    benchmark_id: str, authorization: Optional[str] = Header(None)
):
    """Get detailed task_groups data for a specific longcut benchmark run

    Args:
        benchmark_id: The longcut benchmark ID
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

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

    # Get cancelled function IDs from database
    db_status = await db.get_benchmark_run_status(benchmark_id)
    db_metadata = db_status.get("metadata", {}) if db_status else {}
    cancelled_function_ids = set(db_metadata.get("cancelled_function_ids", []))
    spawned_runs_metadata = db_metadata.get("spawned_runs", [])

    # Compute average programmatic score
    average_programmatic_score = compute_average_programmatic_score(db_metadata)

    # Create mapping from run_id to function_id for cancelled status
    run_to_function_id = {r["run_id"]: r["function_id"] for r in spawned_runs_metadata}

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

                    # Check run state based on files present first
                    has_output = "output.xlsx" in run_data["files"]
                    has_metadata = "metadata.json" in run_data["files"]
                    has_run_json = "run.json" in run_data["files"]

                    if has_output and has_metadata:
                        run_state = "SUCCESS"
                    elif has_metadata and not has_output:
                        run_state = "FAILED"
                    else:
                        # For running state, check if it was cancelled
                        run_function_id = run_to_function_id.get(run_id)
                        if (
                            run_function_id
                            and run_function_id in cancelled_function_ids
                        ):
                            run_state = "CANCELLED"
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
        "average_programmatic_score": average_programmatic_score,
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
    run_id: str,
    include_metadata: bool = False,
    bypass_cache: bool = False,
    authorization: Optional[str] = Header(None),
):
    """Get status and results for a specific benchmark run

    Args:
        run_id: The benchmark run ID
        include_metadata: If True, include full conversation history (skips cache, can be large!)
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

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

        # Compute average programmatic score from metadata
        metadata = status.get("metadata", {})
        average_programmatic_score = compute_average_programmatic_score(metadata)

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
            "average_programmatic_score": average_programmatic_score,
        }

        return JSONResponse(content=run_info)

    # For shortcut/longcut benchmarks, check database first, then filesystem
    if status and status.get("benchmark_type") in ["shortcut", "longcut"]:
        # Check if run directory exists
        run_dir = f"/data/task/{run_id}"

        if not os.path.exists(run_dir):
            # Run exists in database but not in filesystem
            # This can happen for:
            # 1. Cancelled runs
            # 2. Batch worker runs (max_concurrent_sessions) where individual task dirs exist but not parent run dir

            metadata = status.get("metadata", {})
            cancelled_function_ids = metadata.get("cancelled_function_ids", [])
            cancelled_count = len(cancelled_function_ids)

            total_tasks = status.get("total_tasks", 0)
            completed_tasks = status.get("completed_programmatic", 0)
            verifying_tasks = status.get("completed_stage1", 0) - completed_tasks
            failed_tasks = status.get("failed_stage1", 0)

            # Base running count is total minus completed and failed
            base_running = max(
                0, total_tasks - completed_tasks - failed_tasks - verifying_tasks
            )

            if cancelled_count > 0:
                running_tasks = 0
                cancelled_count = base_running
            else:
                running_tasks = base_running
                cancelled_count = 0

            benchmark_type = status.get("benchmark_type", "shortcut")

            # Compute average programmatic score from metadata
            metadata = status.get("metadata", {})
            average_programmatic_score = compute_average_programmatic_score(metadata)

            # Try to load task data from database (for batch worker runs)
            tasks = []
            try:
                programmatic_scores = await db.get_programmatic_scores(run_id=run_id)

                # Group scores by task_id to create task entries
                tasks_map = {}
                for score in programmatic_scores:
                    task_id = score.get("task_id") or score.get("original_task_id")
                    if task_id and task_id not in tasks_map:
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
                            "verification_results": [],
                            "programmatic_score": score["score"],
                        }

                tasks = list(tasks_map.values())
                logging.info(
                    f"Loaded {len(tasks)} tasks from database for run {run_id}"
                )
            except Exception as e:
                logging.warning(
                    f"Could not load tasks from database for run {run_id}: {e}"
                )
                tasks = []

            if benchmark_type == "longcut":
                # Return LongcutBenchmarkRunHttp format for longcut runs
                run_info = {
                    "benchmark_id": run_id,
                    "type": "longcut",
                    "timestamp": status.get("created_at", ""),
                    "modal_url": "",
                    "api_url": status.get("api_url", "https://automation.shortcut.ai"),
                    "target_url": status.get("target_url", ""),
                    "total_runs": total_tasks,
                    "total_vals": completed_tasks
                    * status.get("expected_verifications_per_task", 0),
                    "completed_runs": verifying_tasks,
                    "failed_runs": failed_tasks,
                    "running_runs": running_tasks,
                    "cancelled_runs": cancelled_count,
                    "verifying_runs": 0,
                    "status_counts": {
                        "SUCCESS": verifying_tasks,
                        "FAILED": failed_tasks,
                        "RUNNING": running_tasks,
                        "CANCELLED": cancelled_count,
                    },
                    "metadata": metadata,
                    "average_programmatic_score": average_programmatic_score,
                }
            else:
                # Return BenchmarkRun format for shortcut runs
                is_cancelled = cancelled_count > 0
                run_info = {
                    "run_id": run_id,
                    "type": benchmark_type,
                    "benchmark_type": benchmark_type,
                    "benchmark_name": metadata.get(
                        "benchmark_name", "Shortcut Benchmark"
                    ),
                    "target_url": status.get("target_url", ""),
                    "pr_link": "",
                    "agent_commit_id": status.get("agent_commit_id", ""),
                    "total_tasks": total_tasks,
                    "completed_tasks": verifying_tasks,
                    "failed_tasks": failed_tasks,
                    "running_tasks": running_tasks,
                    "cancelled_tasks": cancelled_count,
                    "verifying_tasks": 0,
                    "tasks": tasks,  # Include task data loaded from database
                    "metadata": metadata,
                    "cancelled": is_cancelled,
                    "average_programmatic_score": average_programmatic_score,
                }

            return JSONResponse(content=run_info)

    # Check if this is a longcut benchmark ID (contains _longcut_ pattern)
    is_longcut_id = "_longcut_" in run_id

    # If we get here, either it's not a shortcut/longcut run or the filesystem directory exists
    # Continue with filesystem-based logic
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

    # Filter programmatic_scores for each task to only include scores matching the trial_number
    for task in tasks:
        task_id = task.get("task_id", "")

        # Extract trial number from task_id
        # Format: "TaskName_run_1" or "Task_Name_With_Underscores_run_1"
        # Look for _run_ followed by digits at the end
        trial_match = re.search(r"_run_(\d+)$", task_id)
        if not trial_match:
            # No run suffix, skip filtering
            continue

        trial_number = int(trial_match.group(1))

        if not task.get("programmatic_scores"):
            continue

        original_count = len(task["programmatic_scores"])
        logging.debug(
            f"Filtering programmatic scores for task {task_id} (trial_number={trial_number}), original count: {original_count}"
        )

        # Filter to only include scores matching this trial number
        # Try matching by trial_number first, but fall back to annotated_output_file path if trial_number is 0
        filtered_scores = []
        for score in task["programmatic_scores"]:
            db_trial_number = score.get("trial_number", 0)

            # If trial_number is valid (> 0), use it for matching
            if db_trial_number > 0:
                if db_trial_number == trial_number:
                    filtered_scores.append(score)
                    logging.debug(f"  ✓ Matched by trial_number: {db_trial_number}")
            else:
                # Fallback: extract run number from annotated_output_file path
                # Path format: "/data/task/{benchmark_id}/task_{task_name}_run_{number}/outputs/..."
                # Example: "/data/task/benchmark_.../task_Waterfall_MixedUse_Investment_Analysis_run_1/outputs/..."
                annotated_file = score.get("annotated_output_file", "")
                if annotated_file:
                    # Look for task_*_run_{number} pattern in the path
                    path_match = re.search(r"/task_.*?_run_(\d+)/", annotated_file)
                    if path_match:
                        file_run_number = int(path_match.group(1))
                        if file_run_number == trial_number:
                            filtered_scores.append(score)
                            logging.debug(
                                f"  ✓ Matched by path: {annotated_file} -> run_{file_run_number}"
                            )
                        else:
                            logging.debug(
                                f"  ✗ Path mismatch: {annotated_file} -> run_{file_run_number} != {trial_number}"
                            )
                    else:
                        logging.debug(
                            f"  ✗ Could not extract run number from path: {annotated_file}"
                        )
                else:
                    logging.debug(
                        "  ✗ Score has trial_number=0 but no annotated_output_file"
                    )

        task["programmatic_scores"] = filtered_scores
        logging.debug(f"  Final filtered count: {len(filtered_scores)}")

    # Get database metadata to include username and cancelled function IDs
    db_status = await db.get_benchmark_run_status(run_id)
    db_metadata = db_status.get("metadata", {}) if db_status else {}

    # Merge file-based metadata with database metadata (file takes precedence)
    # This ensures that fields like trigger_analysis that are updated in the file are reflected
    if metadata:
        try:
            file_metadata_dict = (
                metadata.model_dump() if hasattr(metadata, "model_dump") else {}
            )
            # Only merge specific fields that should come from file metadata
            # Avoid overwriting complex database fields like spawned_functions, cancelled_function_ids
            if "trigger_analysis" in file_metadata_dict:
                db_metadata["trigger_analysis"] = file_metadata_dict["trigger_analysis"]
        except Exception as e:
            logging.warning(f"Could not merge file metadata: {e}")
    cancelled_function_ids = set(db_metadata.get("cancelled_function_ids", []))
    spawned_functions = db_metadata.get("spawned_functions", [])

    # Create mapping from task_id to function_id for cancelled status
    # Handle both batch worker format (task_ids array) and individual task format (task_id)
    task_to_function_id = {}
    for f in spawned_functions:
        if "task_ids" in f:
            # Batch worker format: one function handles multiple tasks
            for task_id in f["task_ids"]:
                task_to_function_id[task_id] = f["function_id"]
        elif "task_id" in f:
            # Individual task format: one function per task
            task_to_function_id[f["task_id"]] = f["function_id"]

    # Update task status to "cancelled" if function was cancelled
    # Only update if task is not already in a final state (completed, error)
    for task in tasks:
        task_id = task.get("task_id", "")
        current_status = task.get("status", "")

        # Only update to cancelled if not already completed or failed
        if (
            task_id in task_to_function_id
            and current_status not in ["completed", "error", "verifying"]
        ) and not task["success"]:
            function_id = task_to_function_id[task_id]
            if function_id in cancelled_function_ids:
                task["status"] = "cancelled"

    # Compute average programmatic score from metadata
    average_programmatic_score = compute_average_programmatic_score(db_metadata)

    # Determine run type and format response accordingly
    if is_longcut_id:
        # For longcut runs, return LongcutBenchmarkRunHttp format
        run_info = {
            "benchmark_id": run_id,
            "type": "longcut",
            "timestamp": db_status.get("created_at", "") if db_status else "",
            "modal_url": "",
            "api_url": db_status.get("api_url", "https://automation.shortcut.ai")
            if db_status
            else "https://automation.shortcut.ai",
            "target_url": db_status.get("target_url", "") if db_status else "",
            "total_runs": len(tasks),
            "total_vals": sum(
                1 for t in tasks if t["status"] == "completed" and t["success"]
            )
            * 1,  # Assuming 1 verification per task
            "completed_runs": sum(
                1 for t in tasks if t["status"] == "completed" and t["success"]
            ),
            "failed_runs": sum(
                1
                for t in tasks
                if t["status"] in ["error", "completed"] and not t.get("success", False)
            ),
            "running_runs": sum(1 for t in tasks if t["status"] == "running"),
            "cancelled_runs": sum(1 for t in tasks if t["status"] == "cancelled"),
            "verifying_runs": sum(1 for t in tasks if t["status"] == "verifying"),
            "status_counts": {
                "SUCCESS": sum(
                    1 for t in tasks if t["status"] == "completed" and t["success"]
                ),
                "FAILED": sum(
                    1
                    for t in tasks
                    if t["status"] in ["error", "completed"]
                    and not t.get("success", False)
                ),
                "RUNNING": sum(1 for t in tasks if t["status"] == "running"),
                "CANCELLED": sum(1 for t in tasks if t["status"] == "cancelled"),
            },
            "metadata": db_metadata,
            "average_programmatic_score": average_programmatic_score,
        }
    else:
        # For shortcut runs, return BenchmarkRun format
        run_info = {
            "run_id": run_id,
            "type": "shortcut",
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
            "cancelled_tasks": sum(1 for t in tasks if t["status"] == "cancelled"),
            "verifying_tasks": sum(1 for t in tasks if t["status"] == "verifying"),
            "tasks": tasks,
            "metadata": db_metadata,
            "average_programmatic_score": average_programmatic_score,
        }

    return JSONResponse(content=run_info)


@benchmark_router.post("/start-longcut")
async def start_longcut(
    request: StartLongcutBenchmarkRequest, authorization: Optional[str] = Header(None)
):
    """Start a longcut benchmark"""
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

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
                        "uuid": test_case.get(
                            "uuid"
                        ),  # Capture task version for historical lookups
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
    print(f"Spawning run_longcut workers for {len(tasks_to_run)} tasks")
    runner = modal.Function.from_name(get_shortcut_runner_app_name(), "run_longcut")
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
                trigger_analysis=request.trigger_analysis,  # Pass trigger_analysis from request
            )

            try:
                # Spawn the worker for this run
                print(f"Spawning run_longcut worker for {current_task_id}")
                function_call = runner.spawn(run_definition)
                spawned_runs.append(
                    {
                        "benchmark_id": current_task_id,
                        "run_id": run_id,
                        "run_index": run_index + 1,
                        "total_runs": repeat_count,
                        "function_id": function_call.object_id,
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
    if username is None:
        return JSONResponse(
            status_code=401,
            content={
                "error": "Authentication required. Valid authorization header not provided."
            },
        )

    # Prepare metadata with username and spawned function IDs
    run_metadata = {"tasks": list(tasks_to_run.keys())}
    if username:
        run_metadata["username"] = username
    if spawned_runs:
        run_metadata["spawned_runs"] = spawned_runs
    # Add trigger_analysis flag to metadata so UI can show analysis dropdowns
    if request.trigger_analysis:
        run_metadata["trigger_analysis"] = True

    await db.create_benchmark_run(
        run_id=benchmark_id,
        benchmark_type="longcut",
        total_tasks=total_tasks,
        expected_verifications_per_task=max_vals,
        expected_programmatic_per_task=expected_prog_per_task,
        api_url=request.api_url,
        metadata=run_metadata,
    )

    # Dual-write to ocean_benchmark_runs for migration to Ocean data lake
    from benchmarking.service.helpers.dual_write import write_to_ocean_benchmark_runs

    # Extract task UUIDs from all_test_data to capture which task version was used
    task_uuid_map = {
        task_id: test_data.get("uuid")
        for task_id, test_data in all_test_data.items()
        if test_data.get("uuid")
    }

    await write_to_ocean_benchmark_runs(
        run_id=benchmark_id,
        benchmark_type="longcut",
        task_runs=tasks_to_run,
        agent_server_url=None,  # Not available in longcut requests
        api_url=request.api_url,
        agent_commit_id=None,  # Not tracked in legacy longcut
        description=None,
        metadata=run_metadata,
        num_verification_runs=max_vals,
        task_uuid_map=task_uuid_map,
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
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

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
    runner = modal.Function.from_name(get_shortcut_runner_app_name(), "run_shortcut")

    # Process each selected test with repeat count
    spawned = []
    failed = []
    spawned_functions = []

    # Prepare all task definitions first (non-blocking)
    tasks_to_spawn = []
    for test_id, repeat_count in tests_to_run.items():
        test_data = test_cases_map.get(test_id)
        if not test_data:
            failed.append({"test_id": test_id, "error": "Test case not found"})
            continue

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
                trigger_analysis=request.trigger_analysis,
            )

            tasks_to_spawn.append((unique_task_id, task_def))

    # Check if we should use batch workers (when max_concurrent_sessions is set)
    use_batch_workers = request.max_concurrent_sessions is not None

    if use_batch_workers:
        # Use batch worker approach: spawn N workers with M/N tasks each
        max_workers = request.max_concurrent_sessions
        total_tasks = len(tasks_to_spawn)

        # Calculate tasks per worker
        tasks_per_worker = (
            total_tasks + max_workers - 1
        ) // max_workers  # Ceiling division

        print(
            f"🔵 Using batch workers: {max_workers} workers, ~{tasks_per_worker} tasks per worker"
        )

        # Get the batch worker function
        batch_runner = modal.Function.from_name(
            get_shortcut_runner_app_name(), "run_shortcut_batch"
        )

        # Partition tasks into batches for each worker
        worker_batches = []
        for worker_idx in range(max_workers):
            start_idx = worker_idx * tasks_per_worker
            end_idx = min(start_idx + tasks_per_worker, total_tasks)
            if start_idx < total_tasks:
                batch_tasks = [
                    task_def for _, task_def in tasks_to_spawn[start_idx:end_idx]
                ]
                worker_batches.append((worker_idx, batch_tasks))

        # Spawn batch workers
        async def spawn_batch_worker(worker_idx, batch_tasks):
            """Spawn a single batch worker"""
            try:
                function_call = await asyncio.to_thread(
                    batch_runner.spawn,
                    batch_tasks,
                    url=request.target_url,
                    report_task_function=None,
                    existing_run_id=request.existing_run_id,
                    benchmark_run_id=request_id,
                )
                return {
                    "success": True,
                    "worker_idx": worker_idx,
                    "num_tasks": len(batch_tasks),
                    "function_id": function_call.object_id,
                    "task_ids": [t.task_id for t in batch_tasks],
                }
            except Exception as e:
                return {
                    "success": False,
                    "worker_idx": worker_idx,
                    "error": str(e),
                    "task_ids": [t.task_id for t in batch_tasks],
                }

        # Spawn all workers in parallel
        worker_results = await asyncio.gather(
            *[
                spawn_batch_worker(worker_idx, batch_tasks)
                for worker_idx, batch_tasks in worker_batches
            ]
        )

        # Process results
        for result in worker_results:
            if result["success"]:
                spawned.extend(result["task_ids"])
                spawned_functions.append(
                    {
                        "worker_idx": result["worker_idx"],
                        "function_id": result["function_id"],
                        "task_ids": result["task_ids"],
                    }
                )
            else:
                for task_id in result["task_ids"]:
                    failed.append({"test_id": task_id, "error": result["error"]})
    else:
        # Original approach: spawn each task individually
        # Spawn tasks in batches to avoid overwhelming the Modal API
        # and to reduce total spawn time by parallelizing the calls
        BATCH_SIZE = 50  # Spawn 50 tasks concurrently at a time

        # Helper function to spawn a single task (defined at function scope to avoid closure issues)
        async def spawn_single_task(
            task_id,
            task_def,
            runner_func,
            target_url,
            existing_run_id,
            benchmark_run_id,
        ):
            """Spawn a single task and return result"""
            try:
                # Run the synchronous spawn call in a thread pool
                function_call = await asyncio.to_thread(
                    runner_func.spawn,
                    task_def,
                    url=target_url,
                    report_task_function=None,
                    existing_run_id=existing_run_id,
                    benchmark_run_id=benchmark_run_id,
                )
                return {
                    "success": True,
                    "task_id": task_id,
                    "function_id": function_call.object_id,
                }
            except Exception as e:
                return {"success": False, "task_id": task_id, "error": str(e)}

        # Process batches
        for i in range(0, len(tasks_to_spawn), BATCH_SIZE):
            batch = tasks_to_spawn[i : i + BATCH_SIZE]

            # Spawn all tasks in this batch concurrently
            batch_results = await asyncio.gather(
                *[
                    spawn_single_task(
                        task_id,
                        task_def,
                        runner,
                        request.target_url,
                        request.existing_run_id,
                        request_id,
                    )
                    for task_id, task_def in batch
                ]
            )

            for result in batch_results:
                if result["success"]:
                    spawned.append(result["task_id"])
                    spawned_functions.append(
                        {
                            "task_id": result["task_id"],
                            "function_id": result["function_id"],
                        }
                    )
                else:
                    failed.append(
                        {"test_id": result["task_id"], "error": result["error"]}
                    )

    # Create benchmark run tracking record in database
    total_tasks = len(spawned)
    tasks_with_golden = sum(
        1 for tid in tests_to_run.keys() if test_cases_map[tid].get("reference_file")
    )
    expected_prog_per_task = 1 if tasks_with_golden > 0 else 0

    # Extract username from authorization header
    username = extract_user_from_auth_header(authorization)
    if username is None:
        return JSONResponse(
            status_code=401,
            content={
                "error": "Authentication required. Valid authorization header not provided."
            },
        )
    print(f"Extracted username: {username}")

    # Prepare metadata with username and spawned function IDs
    run_metadata = {"tests": list(tests_to_run.keys())}
    if username:
        run_metadata["username"] = username
    if spawned_functions:
        run_metadata["spawned_functions"] = spawned_functions
    # Add trigger_analysis flag to metadata so UI can show analysis dropdowns
    if request.trigger_analysis:
        run_metadata["trigger_analysis"] = True
    # Add max_concurrent_sessions to metadata for task execution
    if request.max_concurrent_sessions is not None:
        run_metadata["max_concurrent_sessions"] = request.max_concurrent_sessions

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

    # Dual-write to ocean_benchmark_runs for migration to Ocean data lake
    # Run in background to avoid blocking the response
    from benchmarking.service.helpers.dual_write import write_to_ocean_benchmark_runs

    # Extract task UUIDs from test_cases_map to capture which task version was used
    task_uuid_map = {
        task_id: test_data.get("uuid")
        for task_id, test_data in test_cases_map.items()
        if test_data.get("uuid")
    }

    asyncio.create_task(
        write_to_ocean_benchmark_runs(
            run_id=request_id,
            benchmark_type="shortcut",
            task_runs=tests_to_run,
            agent_server_url=request.target_url,
            api_url=None,  # Not available in legacy StartBenchmarkRequest
            agent_commit_id=request.agent_commit_id,
            description=request.pr_link if request.pr_link else None,
            metadata=run_metadata,
            num_verification_runs=request.num_verification_runs,
            task_uuid_map=task_uuid_map,
        )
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


@benchmark_router.post("/cancel_benchmark/{run_id}")
async def cancel_benchmark(run_id: str, authorization: Optional[str] = Header(None)):
    """
    Cancel a running benchmark by cancelling all spawned Modal functions.

    Args:
        run_id: The benchmark run ID to cancel

    Returns:
    {
        "run_id": "...",
        "cancelled_count": 5,
        "cancelled_functions": ["fc-...", "fc-..."],
        "message": "Cancelled 5 functions"
    }
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    # Get benchmark run status to retrieve spawned function IDs
    status = await db.get_benchmark_run_status(run_id)
    if not status:
        return JSONResponse(
            status_code=404, content={"error": f"Benchmark run {run_id} not found"}
        )

    metadata = status.get("metadata", {})

    # Extract function IDs based on benchmark type
    function_ids_to_cancel = []
    benchmark_type = status.get("benchmark_type")

    if benchmark_type == "shortcut":
        spawned_functions = metadata.get("spawned_functions", [])
        function_ids_to_cancel = [f["function_id"] for f in spawned_functions]
    elif benchmark_type == "longcut":
        spawned_runs = metadata.get("spawned_runs", [])
        function_ids_to_cancel = [r["function_id"] for r in spawned_runs]

    if not function_ids_to_cancel:
        return JSONResponse(
            status_code=400, content={"error": "No spawned functions found to cancel"}
        )

    # Cancel each function using Modal's cancel() method
    cancelled_functions = []
    failed_cancellations = []

    for function_id in function_ids_to_cancel:
        try:
            # Get function call handle and cancel it
            from modal import FunctionCall

            function_call = FunctionCall.from_id(function_id)
            function_call.cancel()
            cancelled_functions.append(function_id)
        except Exception as e:
            logging.error(f"Failed to cancel function {function_id}: {e}")
            failed_cancellations.append({"function_id": function_id, "error": str(e)})

    # Store cancelled function IDs in database metadata
    await db.add_cancelled_function_ids(run_id, cancelled_functions)

    # Update benchmark run status in Ocean and mark all executions as CANCELLED
    try:
        with Ocean() as ocean:
            # Get the benchmark run to find all execution IDs
            benchmark_run = ocean.benchmark_runs.get_by_id(run_id)
            if benchmark_run and benchmark_run.status_by_execution_id:
                # Build dict of execution_id -> CANCELLED for all non-terminal executions
                execution_statuses = {}
                for (
                    exec_id,
                    current_status,
                ) in benchmark_run.status_by_execution_id.items():
                    # Only update executions that aren't already in a terminal state
                    status_enum = ExecutionStatus(current_status)
                    if not status_enum.is_terminal:
                        execution_statuses[exec_id] = ExecutionStatus.CANCELLED

                # Use bulk update to mark all non-terminal executions as cancelled
                if execution_statuses:
                    ocean.status.bulk_update_execution_status(
                        benchmark_run_id=run_id,
                        execution_statuses=execution_statuses,
                        overall_status=BenchmarkRunStatus.CANCELLED,
                    )
                    logging.info(
                        f"Marked {len(execution_statuses)} executions as CANCELLED for run {run_id}"
                    )
                else:
                    # No executions to update, just update overall status
                    ocean.status.update_benchmark_run_status(
                        benchmark_run_id=run_id,
                        overall_status=BenchmarkRunStatus.CANCELLED,
                    )
            else:
                # Fallback: just update overall status (no executions exist yet)
                ocean.status.update_benchmark_run_status(
                    benchmark_run_id=run_id,
                    overall_status=BenchmarkRunStatus.CANCELLED,
                )
        logging.info(f"Updated benchmark run {run_id} status to CANCELLED in Ocean")
    except Exception as e:
        logging.error(f"Failed to update benchmark run status in Ocean: {e}")
        # Continue anyway - the cancellation still happened

    response = {
        "run_id": run_id,
        "cancelled_count": len(cancelled_functions),
        "cancelled_functions": cancelled_functions,
        "message": f"Cancelled {len(cancelled_functions)} functions",
    }

    if failed_cancellations:
        response["failed_cancellations"] = failed_cancellations
        response["warning"] = f"{len(failed_cancellations)} functions failed to cancel"

    return JSONResponse(status_code=200, content=response)


@benchmark_router.post("/analyze_benchmark/{run_id}")
async def analyze_benchmark(run_id: str, authorization: Optional[str] = Header(None)):
    """
    Trigger Kraken analysis for a completed benchmark run.

    This endpoint triggers analysis for all executions in a benchmark run,
    generating trace, task, and summary analyses.

    Args:
        run_id: The benchmark run ID to analyze

    Returns:
        {
            "run_id": "...",
            "status": "started",
            "message": "Analysis started for benchmark run"
        }
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        # Update file-based metadata to mark that analysis has been triggered
        # Try both shortcut and longcut paths
        shortcut_path = f"/data/task/{run_id}/metadata.json"
        longcut_path = f"/data/benchmark_runs/{run_id}/metadata.json"

        metadata_path = None
        if os.path.exists(shortcut_path):
            metadata_path = shortcut_path
        elif os.path.exists(longcut_path):
            metadata_path = longcut_path

        if metadata_path:
            try:
                with open(metadata_path, "r") as f:
                    metadata = json.load(f)

                # Set trigger_analysis to true in metadata
                metadata["trigger_analysis"] = True

                with open(metadata_path, "w") as f:
                    json.dump(metadata, f, indent=2, default=str)

                logging.info(
                    f"Updated file metadata at {metadata_path} for {run_id} to mark analysis as triggered"
                )
            except Exception as e:
                logging.warning(f"Could not update file metadata for {run_id}: {e}")
                # Continue anyway - analysis can still run

        # Update PostgreSQL database metadata to ensure the flag is persisted
        try:
            db_status = await db.get_benchmark_run_status(run_id)
            if db_status:
                db_metadata = db_status.get("metadata", {})
                db_metadata["trigger_analysis"] = True
                await db.update_benchmark_metadata(run_id, db_metadata)
                logging.info(
                    f"Updated PostgreSQL metadata for {run_id} to mark analysis as triggered"
                )
        except Exception as e:
            logging.warning(f"Could not update PostgreSQL metadata for {run_id}: {e}")
            # Continue anyway - analysis can still run

        # Update Ocean database metadata using JSON merge
        try:
            with Ocean() as ocean:
                # Use raw SQL to merge the trigger_analysis flag into existing metadata
                # This preserves other metadata fields while adding/updating trigger_analysis
                ocean.db.execute(
                    """
                    UPDATE ocean_benchmark_runs
                    SET metadata = COALESCE(metadata, '{}'::jsonb) || '{"trigger_analysis": true}'::jsonb,
                        updated_at = %s
                    WHERE run_id = %s
                    """,
                    (datetime.now(), run_id),
                )
                logging.info(
                    f"Updated Ocean database metadata for {run_id} to mark analysis as triggered"
                )
        except Exception as e:
            logging.warning(
                f"Could not update Ocean database metadata for {run_id}: {e}"
            )
            # Continue anyway - analysis can still run

        logging.info(f"Starting Kraken analysis for benchmark run: {run_id}")

        # Start background task with status tracking
        asyncio.create_task(trigger_kraken_analysis_background(run_id))

        return JSONResponse(
            status_code=200,
            content={
                "run_id": run_id,
                "status": "started",
                "message": f"Analysis started for benchmark run {run_id}",
            },
        )

    except Exception as e:
        logging.error(f"Failed to start analysis for {run_id}: {e}")
        return JSONResponse(
            status_code=500, content={"error": f"Failed to start analysis: {str(e)}"}
        )
