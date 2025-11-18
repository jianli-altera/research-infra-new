import asyncio
import glob
import json
import logging
import os
import time
import traceback
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

import httpx
import modal
from fundamental_ocean import Ocean
from fundamental_ocean.analyze.kraken_client import KrakenAgentClient
from fundamental_ocean.migration.langsmith_export.langsmith_utils.core import (
    fetch_traces_from_langsmith,
)
from fundamental_ocean.migration.migration_interface import (
    STAGING_PROJECT,
    infer_project_from_api_url,
)
from fundamental_ocean.migration.utils import (
    find_agent_trace_by_client_id,
)
from fundamental_ocean.modal_utils.app_names import get_app_name
from fundamental_ocean.models import (
    BenchmarkRunStatus,
    ExecutionStatus,
    Task,
    VerificationResult,
)

from benchmarking.deployment.modal_constants import BENCHMARK_SERVICE
from benchmarking.deployment.modal_utils import get_modal_url
from benchmarking.service.request_models import StartBenchmarkRequest
from benchmarking.service.verification_models import VerificationResponse
from benchmarking.type.event import ScoreDataPoint, ShortcutRunnerResult

from .database import BenchmarkDatabase

db = BenchmarkDatabase()


def get_session_api_url() -> str | None:
    """
    Get the deployed session API URL based on the current environment.

    This is computed at deployment time and passed as an environment variable
    to Modal functions.

    Returns:
        The full URL to the session API endpoint, or None if running in CI
        (where session API is not deployed and executor-secret should be used)
    """
    # In CI, session API is not deployed, so return None to trigger fallback
    # to SPREADJS_EXECUTOR_ENDPOINT from executor-secret
    if os.getenv("CI"):
        return None

    # Compute the session API URL based on deployment environment
    # Format: https://{workspace}-{env}--{app-name}-{function-name}.modal.run
    session_app_name = get_app_name("spreadsheet-session-api")
    workspace = "fairies"  # hardcoded to current workspace & env
    modal_env = "dev"  # can make dynamic if we move benchmarking from shortcut workspace to fairies workspace

    return f"https://{workspace}-{modal_env}--{session_app_name}-session-api.modal.run"


def extract_user_from_auth_header(authorization: Optional[str]) -> Optional[str]:
    """
    Extract username from authorization header.

    Expected header: Authorization: Bearer <jwt_token>
    The JWT token contains user information including email.
    For now, we'll extract a simple identifier from the token.
    """
    print(f"Extracting user from authorization header: {authorization}")
    if not authorization:
        return None

    # Case-insensitive check for "Bearer " prefix
    if not authorization.lower().startswith("bearer "):
        return None

    token = authorization[
        7:
    ]  # Remove "Bearer " prefix (case doesn't matter for the token itself)

    if not token:
        return None

    try:
        # Simple extraction - take first 8 characters as identifier
        return token[:8] if len(token) >= 8 else token
    except Exception:
        return None


def compute_average_programmatic_score(metadata: dict) -> float | None:
    """
    Compute average programmatic score from metadata.

    Args:
        metadata: Dictionary containing programmatic_scores list

    Returns:
        Average score rounded to 2 decimal places, or None if no valid scores

    Note:
        Negative scores (typically -1.0) indicate verification failures/errors
        and are excluded from the average calculation.
    """
    programmatic_scores = metadata.get("programmatic_scores", [])
    if not programmatic_scores:
        return None

    valid_scores = [
        score["score"]
        for score in programmatic_scores
        if score.get("score") is not None and score.get("score") >= 0
    ]

    if not valid_scores:
        return None

    return round(sum(valid_scores) / len(valid_scores), 2)


# Initialize Modal Dict for caching completed runs
runs_cache = modal.Dict.from_name("shortcut-runner-cache-temp", create_if_missing=True)


@asynccontextmanager
async def distributed_lock(timeout: int = 30):
    """Simple distributed lock for test database operations"""
    lock_key = "lock:test_db"

    # Try to acquire lock atomically
    for _ in range(timeout * 2):  # Check every 0.5s
        if runs_cache.put(lock_key, True, skip_if_exists=True):
            logging.info("Acquired test_db lock")
            break
        await asyncio.sleep(0.5)
    else:
        logging.error(f"Failed to acquire test_db lock after {timeout}s")
        raise TimeoutError("Could not acquire test_db lock")

    try:
        yield
    finally:
        # Release the lock
        try:
            del runs_cache[lock_key]
            logging.info("Released test_db lock")
        except KeyError:
            # Lock was already released or expired
            pass


# Add this helper function before the API endpoints
async def load_run_metadata(run_dir: str) -> StartBenchmarkRequest | None:
    """Load run metadata from directory, returns None if not found"""
    try:

        def read_metadata():
            with open(os.path.join(run_dir, "metadata.json"), "r") as f:
                return f.read()

        json_content = await asyncio.to_thread(read_metadata)
        return StartBenchmarkRequest.model_validate_json(json_content)
    except Exception as e:
        logging.error(f"Error loading run metadata: {e}")
        return None


# Helper to parse timestamp from run_id
def parse_run_timestamp(run_id: str) -> datetime | None:
    """Extract timestamp from run_id format: benchmark_YYYYMMDD_HHMMSS_hash"""
    try:
        parts = run_id.split("_")
        if len(parts) >= 3 and parts[0] == "benchmark":
            date_str = parts[1]  # YYYYMMDD
            time_str = parts[2]  # HHMMSS
            timestamp_str = f"{date_str}_{time_str}"

            run_time = datetime.strptime(timestamp_str, "%Y%m%d_%H%M%S")
            return run_time.replace(tzinfo=timezone.utc)
    except Exception as e:
        logging.error(f"Error parsing run_id: {e}")
        return None


async def load_verification_results(
    task_id: str, run_dir: str, num_verification_runs: int
) -> List[dict]:  # Remove tuple return, just return verification results
    """
    Load verification results for a task
    Returns: verification_results - List of verification result dicts
    """
    if num_verification_runs == 0:
        return []  # Just return empty list, no status

    task_dir = os.path.join(run_dir, f"task_{task_id}")
    verifications_dir = os.path.join(task_dir, "verifications")

    verification_results = []

    for i in range(num_verification_runs):
        verification_dir = os.path.join(verifications_dir, f"verification_{i}")

        # Check if task.json exists (verification started)
        task_json_path = os.path.join(verification_dir, "task.json")
        task_json_exists = await asyncio.to_thread(os.path.exists, task_json_path)

        if not task_json_exists:
            # Verification hasn't started yet
            continue

        # Read task.json once to get modal URL
        modal_url = None
        try:

            def read_task_json():
                with open(task_json_path, "r") as f:
                    return json.load(f)

            task_data = await asyncio.to_thread(read_task_json)
            modal_url = task_data.get("modal_url")
        except Exception as e:
            logging.error(f"Error reading verification task.json {i}: {e}")

        # Check if result.json exists (verification completed)
        result_json_path = os.path.join(verification_dir, "result.json")
        result_json_exists = await asyncio.to_thread(os.path.exists, result_json_path)

        if result_json_exists:
            # Verification completed - read full result
            try:

                def read_result_json():
                    with open(result_json_path, "r") as f:
                        return f.read()

                result_json = await asyncio.to_thread(read_result_json)
                ver_result = ShortcutRunnerResult.model_validate_json(result_json)

                verification_results.append(
                    {
                        "verification_number": i,
                        "golden_score": ver_result.golden_score,
                        "golden_reason": ver_result.golden_reason,
                        "success": ver_result.success,
                        "modal_url": modal_url,
                        "share_link": ver_result.share_link,
                        "console_errors": ver_result.console_errors,
                    }
                )
            except Exception as e:
                logging.error(f"Error reading verification result {i}: {e}")
                # Still add partial result with just modal URL
                verification_results.append(
                    {
                        "verification_number": i,
                        "golden_score": None,
                        "golden_reason": None,
                        "success": False,  # Mark as failed if we can't read result
                        "modal_url": modal_url,
                        "share_link": "",
                        "console_errors": None,
                    }
                )
        else:
            # Verification started but not completed
            verification_results.append(
                {
                    "verification_number": i,
                    "golden_score": None,
                    "golden_reason": None,
                    "success": None,  # None indicates still running
                    "modal_url": modal_url,
                    "share_link": "",
                    "console_errors": None,
                }
            )

    return verification_results


async def load_run_tasks(run_dir: str, include_metadata: bool = False) -> List[dict]:
    """Load all tasks (completed and running) for a benchmark run

    Args:
        run_dir: Directory containing the run data
        include_metadata: If True, include full conversation history (can be large!)
    """

    # Extract run_id from the directory path
    run_id = os.path.basename(run_dir)

    # Initialize database to fetch programmatic scores
    db = BenchmarkDatabase()
    programmatic_scores_map = {}

    # Fetch all programmatic scores for this run
    try:
        programmatic_scores = await db.get_programmatic_scores(run_id=run_id)
        # Create a map by task_id for easy lookup
        for score in programmatic_scores:
            task_key = score.get("task_id") or score.get("original_task_id")
            if task_key:
                if task_key not in programmatic_scores_map:
                    programmatic_scores_map[task_key] = []
                programmatic_scores_map[task_key].append(score)
    except Exception as e:
        logging.error(f"Failed to fetch programmatic scores: {e}")

    # Helper to read modal_url from task definition file
    async def get_modal_url(task_id: str) -> str | None:
        task_file = os.path.join(run_dir, f"task_{task_id}.json")
        try:

            def read_task_file():
                with open(task_file, "r") as f:
                    return json.load(f)

            task_data = await asyncio.to_thread(read_task_file)
            return task_data.get("modal_url")
        except Exception as e:
            logging.error(f"Error getting modal url: {e}")
            return None

    # Helper to check if done file exists
    async def check_task_done(task_id: str) -> bool:
        """Check if task done file exists"""
        task_dir = os.path.join(run_dir, f"task_{task_id}")
        done_file = os.path.join(task_dir, "done")
        return await asyncio.to_thread(os.path.exists, done_file)

    # Load the metadata once to get num_verification_runs
    metadata = await load_run_metadata(run_dir)
    num_verification_runs = metadata.num_verification_runs if metadata else 0

    # Step 1: Get all task definition files (NOT result files, and NOT golden)
    def get_task_files():
        task_files = glob.glob(os.path.join(run_dir, "task_*.json"))
        # Filter out result files and golden tasks
        return [
            f
            for f in task_files
            if not f.endswith("_result.json") and "_golden" not in f
        ]

    task_files = await asyncio.to_thread(get_task_files)

    # Extract task IDs from file names
    task_ids = []
    for task_file in task_files:
        filename = os.path.basename(task_file)
        task_id = filename[5:-5]  # Remove "task_" prefix and ".json" suffix
        task_ids.append(task_id)

    # Create async function to process a single task
    async def process_task(task_id: str):
        result_file = os.path.join(run_dir, f"task_{task_id}_result.json")

        # Check if result file exists
        result_exists = await asyncio.to_thread(os.path.exists, result_file)

        if not result_exists:
            # Stage 1 not complete - it's running
            modal_url = await get_modal_url(task_id)

            # Get programmatic scores even for running tasks
            task_prog_scores = programmatic_scores_map.get(task_id, [])
            base_task_id = task_id.split("_run_")[0]
            if not task_prog_scores and base_task_id != task_id:
                task_prog_scores = programmatic_scores_map.get(base_task_id, [])

            return {
                "task_id": task_id,
                "status": "running",
                "success": None,
                "output_file": None,
                "total_time_ms": 0,
                "error": None,
                "video_file": None,
                "share_link": "",
                "modal_url": modal_url,
                "programmatic_scores": task_prog_scores,  # Add programmatic scores
            }

        # Stage 1 complete - read the result
        try:

            def read_result():
                with open(result_file, "r") as f:
                    return f.read()

            # Run all operations concurrently
            (
                result_json,
                modal_url,
                done_exists,
                verification_results,
            ) = await asyncio.gather(
                asyncio.to_thread(read_result),
                get_modal_url(task_id),
                check_task_done(task_id),  # Use the helper function
                load_verification_results(task_id, run_dir, num_verification_runs),
            )

            # Determine status based on done file
            status = "completed" if done_exists else "verifying"

            shortcut_result = ShortcutRunnerResult.model_validate_json(result_json)

            # Get programmatic scores for this task
            # Check both the full task_id and the base task_id (without _run_ suffix)
            task_prog_scores = programmatic_scores_map.get(task_id, [])
            base_task_id = task_id.split("_run_")[0]
            if not task_prog_scores and base_task_id != task_id:
                task_prog_scores = programmatic_scores_map.get(base_task_id, [])

            task_data = {
                "task_id": task_id,
                "status": status,
                "success": shortcut_result.success,
                "output_file": shortcut_result.output_file,
                "total_time_ms": shortcut_result.total_time_ms,
                "error": shortcut_result.error,
                "video_file": shortcut_result.video_file,
                "share_link": shortcut_result.share_link,
                "modal_url": modal_url,
                "golden_score": shortcut_result.golden_score,
                "golden_reason": shortcut_result.golden_reason,
                "console_errors": shortcut_result.console_errors,
                "result_json_path": f"{run_dir}/task_{task_id}_result.json",
                "verification_results": verification_results,
                "num_verification_runs": num_verification_runs,
                "programmatic_scores": task_prog_scores,  # Add programmatic scores
            }

            # Optionally include conversation parts (can be very large!)
            if include_metadata:
                task_data["conversation_parts"] = shortcut_result.conversation_parts
                task_data["network_trace"] = shortcut_result.network_trace
                # Add vercel_loop_timings - return empty array for older runs
                task_data["vercel_loop_timings"] = getattr(
                    shortcut_result, "vercel_loop_timings", []
                )

            return task_data
        except Exception as e:
            modal_url = await get_modal_url(task_id)

            # Get programmatic scores even for error tasks
            task_prog_scores = programmatic_scores_map.get(task_id, [])
            base_task_id = task_id.split("_run_")[0]
            if not task_prog_scores and base_task_id != task_id:
                task_prog_scores = programmatic_scores_map.get(base_task_id, [])

            return {
                "task_id": task_id,
                "status": "error",
                "success": False,
                "error": f"Failed to read result file: {str(e)}",
                "output_file": None,
                "total_time_ms": 0,
                "video_file": None,
                "share_link": "",
                "modal_url": modal_url,
                "programmatic_scores": task_prog_scores,  # Add programmatic scores
            }

    # Process all tasks concurrently
    tasks = await asyncio.gather(*[process_task(task_id) for task_id in task_ids])

    return sorted(tasks, key=lambda x: x["task_id"])


def _build_verification_metadata(
    task_definition: Task,
    result: VerificationResponse,
) -> dict:
    """Build metadata for verification result."""
    metadata = {
        **(task_definition.metadata or {}),
        "verification_method": result.verification_type.value,
        "test_id": task_definition.task_id,
    }

    if result.details:
        metadata["programmatic_details"] = result.details
    if result.details_share_link:
        metadata["details_share_link"] = result.details_share_link

    return metadata


def _get_execution_info(
    ocean_execution_id: str,
) -> tuple[Optional[str], Optional[str], int, Optional[str]]:
    """
    Retrieve execution information from Ocean.

    Returns:
        Tuple of (benchmark_run_id, run_id, trial_number, api_url)
    """
    try:
        with Ocean() as ocean:
            execution = ocean.executions.get(execution_id=ocean_execution_id)

            if not execution:
                logging.warning(
                    f"No execution found in Ocean for execution_id={ocean_execution_id}"
                )
                return None, None, 0, None

            trial_number = (
                execution.metadata.get("trial_number", 0) if execution.metadata else 0
            )
            run_id = execution.metadata.get("run_id") if execution.metadata else None
            api_url = (
                execution.execution_context.get("url")
                if execution.execution_context
                else None
            )

            return execution.benchmark_run_id, run_id, trial_number, api_url

    except Exception as e:
        logging.error(f"Failed to retrieve execution from Ocean: {e}", exc_info=True)
        return None, None, 0, None


def _create_score_data(
    task_definition: Task,
    result: VerificationResponse,
    metadata: dict,
    benchmark_run_id: Optional[str],
    trial_number: int,
) -> ScoreDataPoint:
    """Create ScoreDataPoint from verification result and task definition."""
    return ScoreDataPoint(
        task_id=task_definition.task_id,
        reference_data_files=[task_definition.reference_data_files],
        request_id=benchmark_run_id,
        original_task_id=task_definition.task_id,
        task_description=task_definition.description,
        trial_number=trial_number,
        num_verification_runs=0,
        spreadsheet_template_file=task_definition.reference_data_files[0],
        model="claude-sonnet-4-20250514",
        score=result.score,
        timestamp=datetime.now(timezone.utc),
        execution_time_ms=None,
        golden_reason=f"Programmatic verification: {task_definition.task_id}",
        verifier_run_number=0,
        annotated_output_file=result.annotated_output_path,
        metadata=metadata,
    )


async def _save_to_database(
    db: BenchmarkDatabase,
    score_data: ScoreDataPoint,
    verification_type: str,
    task_id: str,
) -> bool:
    """Save programmatic score to database."""
    try:
        await db.save_programmatic_score(
            score_data=score_data,
            verification_type=verification_type,
        )
        logging.info(
            f"Saved programmatic score {score_data.score:.2f} for task {task_id}"
        )
        return True
    except Exception as e:
        logging.error(f"Failed to save programmatic score: {e}", exc_info=True)
        return False


def construct_client_id(
    benchmark_run_id: str,
    task_id: str,
    trial_number: int,
    run_id: Optional[str],
    session_id: Optional[str] = None,
) -> str:
    """
    Construct client ID based on benchmark type.

    Format: benchmark_run_id:task_id:session_id (if provided)
    or benchmark_run_id:task_id_run_trial_number (legacy format without session_id)
    """
    if "longcut" in benchmark_run_id:
        # For longcut benchmarks, use run_id if available, otherwise fall back to standard format
        if run_id:
            return run_id
        # Fallback: if run_id extraction failed, use standard format
        base_id = f"{benchmark_run_id}:{task_id}_run_{trial_number}"
    else:
        base_id = f"{benchmark_run_id}:{task_id}_run_{trial_number}"

    # Append session_id if provided
    if session_id:
        return f"{base_id}:{session_id}"
    return base_id


async def _save_to_ocean_and_link_trace(
    result: VerificationResponse,
    score_data: ScoreDataPoint,
    ocean_execution_id: str,
    benchmark_run_id: str,
    task_id: str,
    trial_number: int,
    run_id: Optional[str],
    api_url: Optional[str],
    fetch_trace: bool = False,
) -> bool:
    """Save verification to Ocean and link LangSmith trace."""
    try:
        await write_programmatic_verification_to_ocean(
            result=result,
            score_data=score_data,
            ocean_execution_id=ocean_execution_id,
        )

        if fetch_trace:
            client_id = construct_client_id(
                benchmark_run_id=benchmark_run_id,
                task_id=task_id,
                trial_number=trial_number,
                run_id=run_id,
            )
            logging.info(
                f"Linking LangSmith trace to benchmark execution for {client_id}"
            )

            link_langsmith_trace_to_benchmark_execution(
                benchmark_run_id=benchmark_run_id,
                ocean_execution_id=ocean_execution_id,
                client_id=client_id,
                api_url=api_url or "",
            )
        else:
            logging.info("Skipping LangSmith trace linking (fetch_trace=False)")

        return True

    except Exception as e:
        logging.error(f"Failed to save to Ocean or link trace: {e}", exc_info=True)
        return False


async def save_programmatic_verification(
    result: VerificationResponse,
    task_definition: Task,
    ocean_execution_id: Optional[str] = None,
    fetch_trace: bool = False,
) -> bool:
    """
    Save programmatic verification result to database and Ocean.

    Args:
        result: The verification result to save
        task_definition: Task definition with all context
        ocean_execution_id: Optional execution ID to attach verification to

    Returns:
        True if all save operations were successful, False otherwise
    """
    if not result.success:
        logging.warning(
            f"Verification failed, but will still persist to database: {result.error}"
        )

    # Early return if no ocean_execution_id provided
    if not ocean_execution_id:
        logging.warning(
            f"No ocean execution ID provided, skipping verification save for task {task_definition.task_id}"
        )
        return False

    # Build metadata
    metadata = _build_verification_metadata(task_definition, result)

    # Get execution information from Ocean
    benchmark_run_id, run_id, trial_number, api_url = _get_execution_info(
        ocean_execution_id
    )

    # Create score data
    score_data = _create_score_data(
        task_definition=task_definition,
        result=result,
        metadata=metadata,
        benchmark_run_id=benchmark_run_id,
        trial_number=trial_number,
    )

    # Save to database
    db = BenchmarkDatabase()
    db_success = await _save_to_database(
        db=db,
        score_data=score_data,
        verification_type=result.verification_type.value,
        task_id=task_definition.task_id,
    )

    if not db_success:
        logging.error("Database save failed, aborting Ocean operations")
        return False

    # Save to Ocean and link trace if we have benchmark_run_id and api_url
    if not benchmark_run_id:
        logging.warning(
            f"No benchmark run ID found for execution {ocean_execution_id}, "
            f"skipping Ocean save and trace linking"
        )
        return False

    ocean_success = await _save_to_ocean_and_link_trace(
        result=result,
        score_data=score_data,
        ocean_execution_id=ocean_execution_id,
        benchmark_run_id=benchmark_run_id,
        task_id=task_definition.task_id,
        trial_number=trial_number,
        run_id=run_id,
        api_url=api_url,
        fetch_trace=fetch_trace,
    )

    return ocean_success


def link_langsmith_trace_to_benchmark_execution(
    benchmark_run_id: str,
    ocean_execution_id: str,
    client_id: str,
    api_url: Optional[str],
):
    """
    Link langsmith trace to benchmark execution.

    This function attempts to fetch and link traces from Langsmith, but will timeout
    after 30 seconds to avoid blocking execution updates.
    """
    print(
        f"🔵 Starting trace linking for execution {ocean_execution_id}, client_id: {client_id}"
    )

    # Infer project with error handling
    try:
        project = (
            infer_project_from_api_url(api_url).value
            if api_url
            else STAGING_PROJECT.value
        )
        print(f"🔵 Using Langsmith project: {project}")
    except Exception as e:
        print(f"⚠️ Failed to infer project from api_url {api_url}: {e}")
        logging.warning(f"Project inference failed, using default: {e}")
        project = STAGING_PROJECT.value

    print(
        f"🔵 Fetching trace for client_id {client_id} from {datetime.now(timezone.utc) - timedelta(minutes=30)} to {datetime.now(timezone.utc)}"
    )

    # Use exact_match=True with the specific client_id to fetch only the trace we need
    # Wrap in try-except to handle timeouts gracefully
    try:
        _, client_id_to_agent_trace_id = fetch_traces_from_langsmith(
            client_id_pattern=client_id,
            start_time=datetime.now(timezone.utc) - timedelta(minutes=30),
            project=project,
            save_to_db=True,
            local_save=False,
            hours_window=2,
            exact_match=True,
        )
    except Exception as e:
        print(f"⚠️ Error fetching traces from Langsmith: {e}")
        logging.warning(f"Langsmith fetch failed for {client_id}: {e}")
        # Continue with fallback to database lookup
        client_id_to_agent_trace_id = {}

    # Get agent_trace_ids from the mapping returned by fetch_traces_from_langsmith
    agent_trace_ids = client_id_to_agent_trace_id.get(client_id)

    if not agent_trace_ids:
        # Fallback to database query for existing traces (e.g., if trace was skipped)
        print(
            f"No agent_trace_ids in mapping for {client_id}, trying database lookup..."
        )
        traces = find_agent_trace_by_client_id(client_id)
        if len(traces) == 0:
            print(f"No traces found for client_id {client_id}")
            return False

        print(f"Found {len(traces)} agent traces for {client_id}")

        # Extract all agent_trace_ids from the traces
        agent_trace_ids = [trace_id for trace_id, _ in traces if trace_id]
        if not agent_trace_ids:
            print(f"No agent trace ids found for {client_id}")
            return False

    with Ocean() as ocean:
        updated_execution = ocean.executions.update(
            ocean_execution_id, agent_trace_ids=agent_trace_ids
        )
        if not updated_execution:
            print(
                f"Failed to update execution {ocean_execution_id} with agent traces {agent_trace_ids}"
            )
            return False
        print(
            f"Successfully updated execution {ocean_execution_id} with agent traces {agent_trace_ids}"
        )


async def write_programmatic_verification_to_ocean(
    result: VerificationResponse,
    score_data: ScoreDataPoint,
    ocean_execution_id: str,
) -> bool:
    """
    Write programmatic verification to Ocean database.

    Args:
        result: Verification result
        score_data: Score data point
        ocean_execution_id: Ocean execution ID to attach to

    Returns:
        True if write was successful, False otherwise
    """
    try:
        with Ocean() as ocean:
            # Query Ocean to verify execution exists
            executions = ocean.executions.get(execution_id=ocean_execution_id)

            if not executions:
                logging.warning(
                    f"No execution found in Ocean for execution_id={ocean_execution_id}"
                )
                return False

            # Build comprehensive metadata
            verification_metadata = {
                # From TaskDefinition
                "task_description": score_data.task_description,
                "trial_number": score_data.trial_number,
                "num_verification_runs": score_data.num_verification_runs,
                "spreadsheet_template_file": score_data.spreadsheet_template_file,
                "reference_data_files": score_data.reference_data_files,
                "model": score_data.model,
                "tags": score_data.tags,
                "programmatic_only": score_data.programmatic_only,
                # Optional fields
                "agent_commit_id": score_data.agent_commit_id,
                "agent_mode": score_data.agent_mode,
                "golden_file": score_data.golden_file,
                "golden_query": score_data.golden_query,
                "golden_diff": score_data.golden_diff,
                "verification_script_path": score_data.verification_script_path,
                # From verification result
                "verifier_run_number": score_data.verifier_run_number,
                "target_url": score_data.target_url,
                "annotated_output_file": score_data.annotated_output_file,
                "verification_method": result.verification_type.value,
            }

            # Merge with existing metadata
            if score_data.metadata:
                verification_metadata.update(score_data.metadata)

            # Create verification object
            verification = VerificationResult(
                verification_id=f"verification_prog_{score_data.task_id}_{score_data.request_id}_{uuid.uuid4().hex[:8]}",
                task_id=score_data.task_id,
                benchmark_run_id=score_data.request_id,
                type=result.verification_type.value,
                score=score_data.score,
                reason=score_data.golden_reason,
                ended_at=str(score_data.timestamp),
                duration_ms=score_data.execution_time_ms,
                metadata=verification_metadata,
            )

            # Add verification to execution
            ocean.executions.add_verifications(ocean_execution_id, [verification])

            logging.info(
                f"Successfully wrote programmatic verification {verification.verification_id} to Ocean"
            )
            return True

    except Exception:
        logging.error(
            f"Failed to write programmatic verification to Ocean: {traceback.format_exc()}"
        )
        return False


# Helper function to resolve file paths
def resolve_path(path: str) -> str:
    """Resolve path to absolute, checking multiple possible locations"""
    p = Path(path)
    if p.is_absolute() and p.exists():
        return str(p)

    # Try with /data/benchmarks prefix
    benchmarks_path = Path("/data/benchmarks") / path.lstrip("/")
    if benchmarks_path.exists():
        return str(benchmarks_path)

    # Try with /data prefix
    data_path = Path("/data") / path.lstrip("/")
    if data_path.exists():
        return str(data_path)

    # Return original path
    return path


def _update_execution_error_metadata(
    ocean: Ocean, execution_id: str, error_message: str
) -> None:
    """Update execution metadata with error information."""
    try:
        execution = ocean.executions.get(execution_id)
        if not execution:
            return

        updated_metadata = execution.metadata or {}
        updated_metadata["error"] = error_message
        updated_metadata["error_timestamp"] = datetime.now(timezone.utc).isoformat()

        ocean.executions.update(execution_id=execution_id, metadata=updated_metadata)
        print(f"🔵 Stored error message in execution metadata for {execution_id}")

    except Exception as meta_error:
        # Don't fail the whole update if metadata update fails
        print(f"⚠️ Failed to update execution metadata with error: {meta_error}")


def _try_update_status_once(
    benchmark_run_id: str,
    execution_id: str,
    status: ExecutionStatus,
    overall_status: Optional[BenchmarkRunStatus],
    error_message: Optional[str],
) -> None:
    """Attempt a single status update using unified status manager (may raise exceptions)."""
    with Ocean() as ocean:
        # Use unified status manager for dual-write consistency
        # Note: overall_status is now auto-calculated, but we still support it for backward compatibility
        if overall_status:
            # If explicit overall_status provided, use bulk update to force it
            success = ocean.status.bulk_update_execution_status(
                benchmark_run_id=benchmark_run_id,
                execution_statuses={execution_id: status},
                overall_status=overall_status,
            )
        else:
            # Standard path: update execution status with auto-calculated overall status
            success = ocean.status.update_execution_status(
                execution_id=execution_id,
                status=status,
                status_reason=error_message,
                benchmark_run_id=benchmark_run_id,
            )

        if not success:
            raise Exception(f"update_status returned False for {execution_id}")

        # Update execution metadata if error message provided
        if error_message and execution_id and status.is_terminal:
            _update_execution_error_metadata(ocean, execution_id, error_message)

    print(f"🔵 Updated status to {status.value} for {execution_id}")


def _log_permanent_failure(
    benchmark_run_id: str,
    execution_id: str,
    status: ExecutionStatus,
    error: Exception,
    max_retries: int,
) -> None:
    """Log when status update fails permanently after all retries."""
    print(
        f"❌ Failed to update status to {status.upper()} for {execution_id} "
        f"after {max_retries} attempts. Last error: {error}"
    )
    logging.error(
        f"Status update failed permanently for {execution_id}",
        extra={
            "benchmark_run_id": benchmark_run_id,
            "execution_id": execution_id,
            "status": status,
            "error": str(error),
        },
        exc_info=True,
    )


def update_benchmark_status(
    benchmark_run_id: str,
    execution_id: str,
    status: ExecutionStatus,
    overall_status: Optional[BenchmarkRunStatus] = None,
    error_message: Optional[str] = None,
    max_retries: int = 3,
) -> bool:
    """
    Helper function to update benchmark execution status with retry logic.

    Uses exponential backoff to retry failed updates, reducing the risk of
    losing status information due to transient network or database issues.
    Uses the unified status manager for dual-write consistency.

    Args:
        benchmark_run_id: The benchmark run ID
        execution_id: The execution ID (ocean_execution_id)
        status: The execution status to set
        overall_status: Optional overall benchmark run status to update (deprecated - auto-calculated)
        error_message: Optional error message to store as status_reason
        max_retries: Maximum number of retry attempts (default 3)

    Returns:
        True if status update succeeded, False if all retries failed
    """
    last_error = None

    for attempt in range(max_retries):
        try:
            _try_update_status_once(
                benchmark_run_id, execution_id, status, overall_status, error_message
            )
            return True

        except Exception as e:
            last_error = e
            is_final_attempt = attempt >= max_retries - 1

            if is_final_attempt:
                _log_permanent_failure(
                    benchmark_run_id, execution_id, status, e, max_retries
                )
                break

            # Exponential backoff: 1s, 2s, 4s
            backoff_time = 2**attempt
            print(
                f"⚠️ Attempt {attempt + 1}/{max_retries} failed to update status "
                f"to {status.upper()} for {execution_id}: {e}. "
                f"Retrying in {backoff_time}s..."
            )
            time.sleep(backoff_time)

    return False


async def trigger_kraken_analysis_background(benchmark_run_id: str) -> None:
    """
    Trigger Kraken analysis in background without blocking the caller.

    This function runs Kraken analysis (a potentially long-running operation)
    in a background task, logging results/errors without raising exceptions.

    Args:
        benchmark_run_id: The benchmark run ID to analyze
    """
    try:
        # Run Kraken analysis (blocking operation) with proper resource cleanup
        with KrakenAgentClient() as kraken_client:
            kraken_result = await asyncio.to_thread(
                kraken_client.summary_process,
                benchmark_run_id=benchmark_run_id,
            )
            print(f"🔵 Kraken analysis completed: {kraken_result}")
            logging.info(
                f"Kraken analysis completed for {benchmark_run_id}: {kraken_result}"
            )

    except Exception as e:
        print(f"⚠️ Kraken analysis failed: {e}")
        logging.error(f"Kraken analysis failed for {benchmark_run_id}: {e}")


async def trigger_kraken_analysis_via_endpoint(benchmark_run_id: str) -> None:
    """
    Trigger Kraken analysis via HTTP endpoint in background without blocking the caller.

    This function calls the analyze_benchmark endpoint to trigger Kraken analysis,
    centralizing the analysis logic in one place and ensuring consistent behavior
    for both automatic and manual triggers.

    Args:
        benchmark_run_id: The benchmark run ID to analyze
    """
    try:
        # Construct the benchmark service URL
        # In Modal: https://{workspace}-{env}--{app-name}-benchmark-api.modal.run
        # This automatically handles dev username prefixes and prod URLs
        service_url = get_modal_url(BENCHMARK_SERVICE, "benchmark-api")
        endpoint = f"{service_url}/analyze_benchmark/{benchmark_run_id}"

        logging.info(f"Calling analyze_benchmark endpoint: {endpoint}")

        # Make POST request to trigger analysis
        # The endpoint handles:
        # - Metadata updates
        # - Background task creation
        # - Analysis execution
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(endpoint)
            response.raise_for_status()
            result = response.json()
            logging.info(f"Kraken analysis triggered successfully: {result}")

    except httpx.HTTPError as e:
        logging.error(f"HTTP error triggering analysis for {benchmark_run_id}: {e}")
    except Exception as e:
        logging.error(
            f"Unexpected error triggering analysis for {benchmark_run_id}: {e}"
        )
