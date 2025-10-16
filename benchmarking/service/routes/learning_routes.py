import logging
import os
import shutil
import uuid
from pathlib import Path
from typing import Optional

import modal
from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from benchmarking.service.constants import SHORTCUT_RUNNER_APP_NAME
from benchmarking.service.database import BenchmarkDatabase
from benchmarking.type.event import TaskDefinition

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Create router instance
learning_router = APIRouter(prefix="/learning", tags=["learning"])
db = BenchmarkDatabase()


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


async def save_score_and_track_progress(
    benchmark_id: str,
    task_id: str,
    score: float,
    verification_type: str,
    input_file: str,
    golden_file: str,
    agent_output: str,
    annotated_output_file: str = None,
    user_query: str = "",
    tags: list = None,
    model: str = "",
    target_url: str = None,
    summary: str = None,
    share_link: str = None,
) -> None:
    """
    Save programmatic verification score to database and track benchmark progress.

    Args:
        benchmark_id: The benchmark run ID
        task_id: The task identifier
        score: Verification score (0-10)
        verification_type: Type of verification performed
        input_file: Path to input file
        golden_file: Path to golden/reference file
        agent_output: Path to agent output file
        annotated_output_file: Path to colored/annotated output file
        user_query: Optional task description
        tags: Optional list of tags
        model: Model used for verification
        target_url: Target URL for benchmark
        summary: Optional verification summary
        share_link: Optional share link for annotated file
    """
    from benchmarking.programmatic_verification.verification_core import (
        ProgrammaticVerificationResult,
    )
    from benchmarking.service.utils import (
        save_programmatic_verification,
    )

    try:
        # Create TaskDefinition
        task_def = TaskDefinition(
            request_id=benchmark_id,
            task_id=task_id,
            original_task_id=task_id,
            task_description=user_query,
            trial_number=0,
            num_verification_runs=0,
            spreadsheet_template_file=input_file,
            reference_data_files=[],
            model=model,
            tags=tags or [],
            golden_file=golden_file,
        )

        # Create verification result
        result = ProgrammaticVerificationResult(
            score=score,
            verification_type=verification_type,
            annotated_output_path=annotated_output_file,
            details=summary,
            details_share_link=share_link,
            success=True,
        )

        # Save to database and Ocean
        is_longcut = "longcut" in benchmark_id.lower()
        await save_programmatic_verification(
            result=result,
            task_definition=task_def,
            target_url=target_url,
            db=db,
            ocean_execution_id=None,  # External benchmarks don't have Ocean execution IDs
            is_longcut=is_longcut,
        )

        # Update benchmark run progress
        await db.increment_programmatic_complete(benchmark_id)

        logger.info(f"Saved score to benchmark {benchmark_id} for task {task_id}")
    except Exception as e:
        logger.error(f"Failed to save benchmark score: {e}")


async def get_and_validate_test_case(task_id: str) -> tuple[dict, str, str]:
    """
    Get test case from database and validate that all required files exist.

    Args:
        task_id: Task identifier

    Returns:
        Tuple of (test_case_dict, resolved_input_path, resolved_golden_path)

    Raises:
        ValueError: If test case not found or files missing
    """
    # Get test case from database
    test_case = await db.get_test_case(task_id)
    if not test_case:
        raise ValueError(f"Test case '{task_id}' not found in database")

    # Extract and validate file paths
    initial_file = test_case.get("initial_file")
    reference_file = test_case.get("reference_file")

    if not initial_file:
        raise ValueError(f"Test case '{task_id}' missing initial_file")
    if not reference_file:
        raise ValueError(f"Test case '{task_id}' missing reference_file (golden file)")

    # Resolve file paths
    initial_file_path = resolve_path(initial_file)
    golden_file_path = resolve_path(reference_file)

    # Validate that files exist
    if not Path(initial_file_path).exists():
        raise ValueError(f"Initial file not found at: {initial_file_path}")
    if not Path(golden_file_path).exists():
        raise ValueError(f"Golden file not found at: {golden_file_path}")

    return test_case, initial_file_path, golden_file_path


def run_verification_for_task(
    test_case: dict,
    initial_file_path: str,
    golden_file_path: str,
    agent_output_path: str,
    work_dir: str,
    benchmark_run_id: Optional[str] = None,
    verification_type_override: Optional[str] = None,
) -> tuple[float, str, str]:
    """
    Run programmatic verification for a test case.

    Args:
        test_case: Test case dict from database with task metadata
        initial_file_path: Path to input file
        golden_file_path: Path to golden/reference file
        agent_output_path: Path to agent output file
        work_dir: Working directory to save colored output
        benchmark_run_id: Optional benchmark run ID for tracking
        verification_type_override: Optional explicit verification type to use

    Returns:
        Tuple of (score 0-10, verification_type, annotated_output_path)
    """
    from benchmarking.programmatic_verification.verification_core import (
        ProgrammaticVerificationInput,
        run_programmatic_verification,
    )

    # Extract task info from test case
    tags = test_case.get("tags", [])
    task_id = test_case.get("task_id", "unknown")
    user_query = test_case.get("user_query", f"Task {task_id}")

    # Use benchmark_run_id if provided, otherwise generate unique ID for standalone verification
    request_id = benchmark_run_id or f"verify_{uuid.uuid4().hex[:8]}"

    # Create TaskDefinition from test case
    task_def = TaskDefinition(
        request_id=request_id,  # This is the benchmark_run_id
        original_task_id=task_id,
        task_description=user_query,
        task_id=task_id,
        trial_number=0,
        num_verification_runs=1,
        spreadsheet_template_file=initial_file_path,
        reference_data_files=[],
        model="claude-sonnet-4-20250514",
        tags=tags,
        golden_file=golden_file_path,
    )

    # Create verification input
    verification_input = ProgrammaticVerificationInput(
        task_definition=task_def,
        agent_output_path=agent_output_path,
        input_file_path=initial_file_path,
        golden_file_path=golden_file_path,
        work_dir=work_dir,
        generate_colored_output=True,
        verification_type_override=verification_type_override,
    )

    # Run verification
    result = run_programmatic_verification(verification_input)

    if not result.success:
        raise Exception(f"Verification failed: {result.error}")

    if not result.annotated_output_path:
        raise FileNotFoundError("Annotated output file was not created by verifier")

    return result.score, result.verification_type, result.annotated_output_path


class VerificationRequest(BaseModel):
    """Request model for verification - only needs output file and task ID"""

    output_file: str  # Path to agent output file
    task_id: str  # Task identifier to get test info from database
    benchmark_id: Optional[str] = None  # Optional benchmark ID for tracking
    summarize: bool = False  # Whether to generate AI summary (expensive)
    verification_type: Optional[str] = (
        None  # Optional: specify verifier (spreadsheet_benchmark, accuracy, root_cause, placement, overwriting, hardcodes)
    )


class VerificationResponse(BaseModel):
    """Response model for verification"""

    score: float  # Score from 0.0 to 10.0
    verification_type: str  # Either "from_script" or "from_fallback"
    success: bool
    error: Optional[str] = None


class RegisterBenchmarkRequest(BaseModel):
    """Request model for registering an external benchmark"""

    benchmark_name: str  # Descriptive name
    total_tasks: int  # Expected number of tasks
    expected_verifications_per_task: int = 0  # Expected verifications per task
    target_url: Optional[str] = None
    agent_commit_id: Optional[str] = None
    metadata: Optional[dict] = None


class RegisterBenchmarkResponse(BaseModel):
    """Response model for benchmark registration"""

    benchmark_id: str  # Generated unique ID
    success: bool
    error: Optional[str] = None


@learning_router.post("/register-benchmark")
async def register_benchmark(
    request: RegisterBenchmarkRequest,
) -> RegisterBenchmarkResponse:
    """
    Register an external benchmark and get a unique ID for tracking.

    External benchmarks can then pass this ID when calling /verify or /verify-with-file
    to track scores and completion status in the database.
    """
    try:
        benchmark_id = await db.register_external_benchmark(
            benchmark_name=request.benchmark_name,
            total_tasks=request.total_tasks,
            expected_verifications_per_task=request.expected_verifications_per_task,
            target_url=request.target_url,
            agent_commit_id=request.agent_commit_id,
            metadata=request.metadata,
        )

        if not benchmark_id:
            return RegisterBenchmarkResponse(
                benchmark_id="",
                success=False,
                error="Failed to register benchmark in database",
            )

        logger.info(
            f"Registered external benchmark '{request.benchmark_name}' with ID: {benchmark_id}"
        )
        return RegisterBenchmarkResponse(benchmark_id=benchmark_id, success=True)

    except Exception as e:
        logger.error(f"Benchmark registration failed: {str(e)}")
        return RegisterBenchmarkResponse(benchmark_id="", success=False, error=str(e))


@learning_router.post("/verify")
async def verify(request: VerificationRequest) -> VerificationResponse:
    """
    Run programmatic verification for ML team.

    Takes only the output file path and task ID.
    Retrieves input file and golden file paths from the database.
    Uses accuracy verifier to generate colored output.
    Optionally generates AI summary if summarize=true.
    """
    work_dir = None

    try:
        # Get and validate test case
        (
            test_case,
            initial_file_path,
            golden_file_path,
        ) = await get_and_validate_test_case(request.task_id)

        # Resolve agent output path
        agent_output_path = resolve_path(request.output_file)
        if not Path(agent_output_path).exists():
            error_msg = f"Agent output file not found at: {agent_output_path}"
            logger.error(error_msg)
            return VerificationResponse(
                score=0.0, verification_type="error", success=False, error=error_msg
            )

        # Extract metadata from test case
        tags = test_case.get("tags", [])
        user_query = test_case.get("user_query", f"Task {request.task_id}")

        logger.info(f"Running verification for task_id: {request.task_id}")
        logger.info(f"Input file: {initial_file_path}")
        logger.info(f"Golden file: {golden_file_path}")
        logger.info(f"Agent output: {agent_output_path}")

        # Create temp directory for colored output
        work_dir = f"/data/tmp/verify_{uuid.uuid4().hex[:8]}"
        os.makedirs(work_dir, exist_ok=True)

        # Copy agent output to work directory so verifier can create colored version
        work_agent_path = os.path.join(work_dir, "output.xlsx")
        shutil.copyfile(agent_output_path, work_agent_path)

        # Run verification
        score, verification_type, annotated_output_path = run_verification_for_task(
            test_case=test_case,
            initial_file_path=initial_file_path,
            golden_file_path=golden_file_path,
            agent_output_path=work_agent_path,
            work_dir=work_dir,
            benchmark_run_id=request.benchmark_id,  # Pass benchmark_run_id for tracking
            verification_type_override=request.verification_type,  # Allow user to specify verifier
        )

        logger.info(
            f"Verification completed - Score: {score:.2f}, Type: {verification_type}"
        )

        # Generate score summary if requested (expensive operation)
        score_summary = None
        share_link = None
        if request.summarize:
            try:
                # Create minimal TaskDefinition for summary function
                task_def = TaskDefinition(
                    request_id="verify",
                    task_id=request.task_id,
                    original_task_id=request.task_id,
                    task_description=user_query,
                    trial_number=0,
                    num_verification_runs=1,
                    spreadsheet_template_file=initial_file_path,
                    reference_data_files=[],
                    model="claude-sonnet-4-20250514",
                    tags=tags,
                    golden_file=golden_file_path,
                )

                summarize_handle = modal.Function.from_name(
                    SHORTCUT_RUNNER_APP_NAME, "summarize_programmatic_score"
                )

                logger.info("Calling summarize_programmatic_score...")
                score_summary, share_link = summarize_handle.remote(
                    output_file=annotated_output_path,
                    golden_file=golden_file_path,
                    task_definition=task_def,
                )
                logger.info(f"Generated score summary: {len(score_summary)} characters")
            except Exception as e:
                logger.error(f"Failed to generate score summary: {e}")
                score_summary = f"Summary generation failed: {str(e)}"

        # If benchmark_id provided, save score to database and track progress
        if request.benchmark_id:
            is_longcut = "longcut" in request.benchmark_id.lower()
            await save_score_and_track_progress(
                benchmark_id=request.benchmark_id,
                task_id=request.task_id,
                score=score,
                verification_type=verification_type,
                input_file=initial_file_path,
                golden_file=golden_file_path,
                agent_output=agent_output_path,
                annotated_output_file=annotated_output_path,
                user_query=user_query,
                tags=tags,
                summary=score_summary,
                share_link=share_link,
                is_longcut=is_longcut,
            )

        return VerificationResponse(
            score=score, verification_type=verification_type, success=True
        )

    except ValueError as e:
        # Validation errors (test case not found, files missing, etc.)
        logger.error(f"Validation error: {str(e)}")
        return VerificationResponse(
            score=0.0, verification_type="error", success=False, error=str(e)
        )
    except Exception as e:
        logger.error(f"Verification failed: {str(e)}")
        import traceback

        logger.error(traceback.format_exc())
        return VerificationResponse(
            score=0.0, verification_type="error", success=False, error=str(e)
        )
    finally:
        # Clean up temp directory
        if work_dir and os.path.exists(work_dir):
            try:
                shutil.rmtree(work_dir)
                logger.info(f"Cleaned up work directory: {work_dir}")
            except Exception as e:
                logger.error(f"Failed to clean up work directory {work_dir}: {e}")


@learning_router.post("/verify-with-file")
async def verify_with_file(
    task_id: str = Form(...),
    output_file: UploadFile = File(...),
    benchmark_id: Optional[str] = Form(None),
    summarize: bool = Form(False),
):
    """
    Run programmatic verification with file upload.

    Takes a task ID and output file (actual file, not path), runs programmatic
    verification using accuracy verifier, and returns the score, optional summary,
    and annotated file as a blob.

    Args:
        task_id: Task identifier to get test info from database
        output_file: Agent output file (uploaded)
        benchmark_id: Optional benchmark ID for tracking
        summarize: Whether to generate AI summary (default False, expensive)

    Returns:
        JSON response with score, annotated file (base64), and optional summary
    """
    work_dir = None

    try:
        # Get and validate test case
        (
            test_case,
            initial_file_path,
            golden_file_path,
        ) = await get_and_validate_test_case(task_id)

        # Extract metadata from test case
        tags = test_case.get("tags", [])
        user_query = test_case.get("user_query", f"Task {task_id}")

        # Create temp directory in GCS-mounted volume
        work_dir = f"/data/tmp/verify_{uuid.uuid4().hex[:8]}"
        os.makedirs(work_dir, exist_ok=True)
        logger.info(f"Created work directory: {work_dir}")

        # Save uploaded file to work directory
        agent_output_path = os.path.join(work_dir, "output.xlsx")
        with open(agent_output_path, "wb") as f:
            shutil.copyfileobj(output_file.file, f)
        logger.info(f"Saved uploaded file to: {agent_output_path}")

        # Run verification using shared helper
        score, verification_type, annotated_output_path = run_verification_for_task(
            test_case=test_case,
            initial_file_path=initial_file_path,
            golden_file_path=golden_file_path,
            agent_output_path=agent_output_path,
            work_dir=work_dir,
            benchmark_run_id=benchmark_id,  # Pass benchmark_run_id for tracking
        )

        logger.info(
            f"Verification completed - Score: {score:.2f}, Type: {verification_type}"
        )

        # Generate score summary if requested (expensive operation)
        score_summary = ""
        share_link = None
        if summarize:
            try:
                # Create minimal TaskDefinition for summary function
                task_def = TaskDefinition(
                    request_id="verify_with_file",
                    task_id=task_id,
                    original_task_id=task_id,
                    task_description=user_query,
                    trial_number=0,
                    num_verification_runs=1,
                    spreadsheet_template_file=initial_file_path,
                    reference_data_files=[],
                    model="claude-sonnet-4-20250514",
                    tags=tags,
                    golden_file=golden_file_path,
                )

                summarize_handle = modal.Function.from_name(
                    SHORTCUT_RUNNER_APP_NAME, "summarize_programmatic_score"
                )

                logger.info("Calling summarize_programmatic_score...")
                score_summary, share_link = summarize_handle.remote(
                    output_file=annotated_output_path,
                    golden_file=golden_file_path,
                    task_definition=task_def,
                )
                logger.info(f"Generated score summary: {len(score_summary)} characters")
            except Exception as e:
                logger.error(f"Failed to generate score summary: {e}")
                score_summary = f"Summary generation failed: {str(e)}"

        # If benchmark_id provided, save score to database and track progress
        if benchmark_id:
            is_longcut = "longcut" in benchmark_id.lower()
            await save_score_and_track_progress(
                benchmark_id=benchmark_id,
                task_id=task_id,
                score=score,
                verification_type=verification_type,
                input_file=initial_file_path,
                golden_file=golden_file_path,
                agent_output=agent_output_path,
                annotated_output_file=annotated_output_path,
                user_query=user_query,
                tags=tags,
                summary=score_summary if summarize else None,
                share_link=share_link,
                is_longcut=is_longcut,
            )

        # Read annotated file and encode as base64
        import base64

        with open(annotated_output_path, "rb") as f:
            annotated_file_bytes = f.read()

        annotated_file_base64 = base64.b64encode(annotated_file_bytes).decode("utf-8")

        # Prepare JSON response
        response_data = {
            "success": True,
            "score": round(score, 2),
            "verification_type": verification_type,
            "annotated_file": {
                "filename": f"{task_id}_annotated.xlsx",
                "content_base64": annotated_file_base64,
                "size_bytes": len(annotated_file_bytes),
            },
            "metadata": {},
        }

        # Add optional summary fields
        if summarize:
            response_data["score_summary"] = score_summary
            if share_link:
                response_data["metadata"]["share_link"] = share_link

        logger.info(
            f"Returning results for task '{task_id}': score={score:.2f}, "
            f"file_size={len(annotated_file_bytes)} bytes, summarize={summarize}"
        )

        return JSONResponse(content=response_data)

    except ValueError as e:
        # Validation errors (test case not found, files missing, etc.)
        logger.error(f"Validation error: {str(e)}")
        return JSONResponse(
            status_code=400,
            content={"error": str(e)},
        )
    except Exception as e:
        logger.error(f"Verification with file failed: {str(e)}")
        import traceback

        logger.error(traceback.format_exc())

        return JSONResponse(
            status_code=500,
            content={"error": f"Verification failed: {str(e)}"},
        )

    finally:
        # Clean up temp directory from GCS
        if work_dir and os.path.exists(work_dir):
            try:
                shutil.rmtree(work_dir)
                logger.info(f"Cleaned up work directory: {work_dir}")
            except Exception as e:
                logger.error(f"Failed to clean up work directory {work_dir}: {e}")
