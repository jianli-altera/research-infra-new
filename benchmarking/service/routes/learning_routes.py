import base64
import logging
import os
import shutil
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from benchmarking.programmatic_verification.verification_core import (
    VerificationResponse,
)
from benchmarking.service.database import BenchmarkDatabase
from benchmarking.service.verifier import run_verification_impl
from fundamental_ocean import Ocean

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


class VerificationRequest(BaseModel):
    """Request model for verification - only needs output file and task ID"""

    output_file: str  # Path to agent output file
    task_id: str  # Task identifier to get test info from database
    benchmark_id: Optional[str] = None  # Optional benchmark ID for tracking
    summarize: bool = False  # Whether to generate AI summary (expensive)
    verification_type: Optional[str] = (
        None  # Optional: specify verifier (spreadsheet_benchmark, accuracy, root_cause, placement, overwriting, hardcodes)
    )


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

        task_def = None
        with Ocean() as ocean:
            task_def = ocean.tasks.get(task_id=request.task_id)
            if not task_def:
                raise ValueError(f"Task not found: {request.task_id}")

        # Run verification
        result = await run_verification_impl(
            agent_output_files=[agent_output_path],
            task_definition=task_def,
            verification_type=request.verification_type,
            summarize=request.summarize,
        )
        if not result.success:
            raise Exception(f"Verification failed: {result.error}")

        if not result.annotated_output_path:
            raise FileNotFoundError("Annotated output file was not created by verifier")

        logger.info(
            f"Verification completed - Score: {result.score:.2f}, Type: {result.verification_type.value}"
        )

        # Return successful verification result
        return result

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

    # Create temp directory in GCS-mounted volume
    work_dir = f"/data/tmp/verify_{uuid.uuid4().hex[:8]}"
    os.makedirs(work_dir, exist_ok=True)
    logger.info(f"Created work directory: {work_dir}")

    try:
        # Save uploaded file to work directory
        agent_output_path = os.path.join(work_dir, "output.xlsx")
        with open(agent_output_path, "wb") as f:
            shutil.copyfileobj(output_file.file, f)
        logger.info(f"Saved uploaded file to: {agent_output_path}")

        task_def = None
        with Ocean() as ocean:
            task_def = ocean.tasks.get(task_id=task_id)
            if not task_def:
                raise ValueError(f"Task not found: {task_id}")

        result = await run_verification_impl(
            agent_output_files=[agent_output_path], task_definition=task_def
        )
        if not result.success:
            raise Exception(f"Verification failed: {result.error}")

        if not result.annotated_output_path:
            raise FileNotFoundError("Annotated output file was not created by verifier")

        score = result.score
        verification_type = result.verification_type.value
        annotated_output_path = result.annotated_output_path

        logger.info(
            f"Verification completed - Score: {score:.2f}, Type: {verification_type}"
        )

        # Read annotated file and encode as base64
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
            "score_summary": result.details,
            "share_link": result.details_share_link,
        }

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
