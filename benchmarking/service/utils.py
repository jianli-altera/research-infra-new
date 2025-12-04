import logging
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fundamental_ocean import Ocean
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

from benchmarking.service.db.database import BenchmarkDatabase
from benchmarking.service.type.event import ScoreDataPoint
from benchmarking.service.type.verification_models import VerificationResponse

db = BenchmarkDatabase()


def get_session_api_url() -> str | None:
    """
    Get the deployed session API URL based on the current environment.

    This is computed at deployment time and passed as an environment variable
    to Modal functions.

    Returns:
        The full URL to the session API endpoint
    """
    # Compute the session API URL based on deployment environment
    # Format: https://{workspace}-{env}--{app-name}-{function-name}.modal.run
    session_app_name = get_app_name("spreadsheet-session")
    workspace = "fairies"  # hardcoded to current workspace & env
    modal_env = "dev"  # Session API always deploys to dev environment

    return f"https://{workspace}-{modal_env}--{session_app_name}-api.modal.run"


def extract_user_from_auth_header(authorization: Optional[str]) -> Optional[str]:
    """
    Extract username from authorization header.

    This is a wrapper that returns only the email for compatibility with existing code.
    For full user information, use benchmarking.service.auth.extract_user_from_auth_header

    Args:
        authorization: Authorization header value

    Returns:
        Email address if authentication succeeds, None otherwise
    """
    from benchmarking.service.auth import (
        extract_user_from_auth_header as extract_user_info,
    )

    user_info = extract_user_info(authorization)
    if user_info:
        return user_info.get("email")
    return None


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
    for attempt in range(max_retries):
        try:
            _try_update_status_once(
                benchmark_run_id, execution_id, status, overall_status, error_message
            )
            return True

        except Exception as e:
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
