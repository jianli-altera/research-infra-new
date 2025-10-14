import asyncio
import json
import logging
import os
import shutil
import tempfile
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import boto3
import modal
from modal import current_function_call_id

from benchmarking.deployment.image import image, image_with_playwright
from benchmarking.deployment.secret import (
    anthropic_secret,
    better_auth_secret,
    gcs_secret,
    shortcut_secret,
    vercel_secret,
)
from benchmarking.deployment.volume import gcp_test_bucket
from benchmarking.service.constants import (
    MAX_CONCURRENT_QUERIES,
    SHORTCUT_RUNNER_APP_NAME,
)
from benchmarking.service.database import BenchmarkDatabase, safe_track_benchmark
from benchmarking.type.event import LongcutRunDefinition, ScoreDataPoint, TaskDefinition

# Ocean SDK imports for writing executions and verifications
from fundamental_ocean import Ocean
from fundamental_ocean.migration.retrieve_benchmark_run import (
    retrieve_longcut_benchmark,
)
from fundamental_ocean.models import AgentTrace, BenchmarkExecution, VerificationResult
from fundamental_ocean.utils.modal_utils import LANGSMITH_SECRET

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

app = modal.App(name=SHORTCUT_RUNNER_APP_NAME)
# Create a separate app for verification endpoints
verification_app = modal.App(name="verification-api")
proxy = modal.Proxy.from_name("shortcut-benchmark", environment_name="staging")

COOKIE_FILE = "/data/metadata/cookie/cookie.json"
BASE_QUEUE_NAME = "playwright-runner-queue"


# Modal Queue for regulating concurrent Playwright queries
# Queue name is dynamically determined - find the latest playwright-runner-queue-* queue
# or create a new one during initialization
def get_playwright_queue():
    """Get the current playwright queue by finding the most recent one."""
    try:
        queues = modal.Queue.objects.list()
        for queue in queues:
            if BASE_QUEUE_NAME in queue.name and SHORTCUT_RUNNER_APP_NAME in queue.name:
                return modal.Queue.from_name(queue.name)
    except Exception as e:
        print(f"Failed to get playwright queue: {e}")
        raise e


@app.function(
    image=image,
    secrets=[gcs_secret],
)
def initialize_playwright_queue():
    """
    Initialize the playwright queue with exactly MAX_CONCURRENT_QUERIES tokens.
    This should be run once after deployment via `modal run`.

    Strategy:
    1. List all queues with this app name
    2. Delete all of them (old containers won't fail, they'll just put to deleted queues)
    3. Create a new queue with a UUID suffix:
    4. Populate with MAX_CONCURRENT_QUERIES tokens

    This ensures no race conditions and no need to manually track versions.
    """
    print(f"🔧 Initializing playwright queue with {MAX_CONCURRENT_QUERIES} tokens...")

    # List all queues and find ones matching our pattern
    all_queues = modal.Queue.objects.list()
    for queue in all_queues:
        if BASE_QUEUE_NAME in queue.name and SHORTCUT_RUNNER_APP_NAME in queue.name:
            try:
                modal.Queue.delete(queue.name)
                print(f"🔧 Deleted old queue: {queue.name}")
            except Exception:
                print("Failed to delete queue")

    new_queue_name = (
        f"{BASE_QUEUE_NAME}-{SHORTCUT_RUNNER_APP_NAME}-{uuid.uuid4().hex[:8]}"
    )
    # Create a new queue with UUID suffix
    fresh_queue = modal.Queue.from_name(new_queue_name, create_if_missing=True)

    # Add exactly MAX_CONCURRENT_QUERIES tokens
    for i in range(MAX_CONCURRENT_QUERIES):
        fresh_queue.put(i)

    final_len = fresh_queue.len()
    print(f"✅ Playwright queue '{new_queue_name}' initialized with {final_len} tokens")
    return fresh_queue


def acquire_playwright_slot(timeout: int = 300) -> int:
    """Acquire a slot from the playwright queue.

    Args:
        timeout: Maximum seconds to wait for a slot (default: 300 = 5 minutes)

    Returns:
        Token ID representing the acquired slot

    Raises:
        TimeoutError: If no slot becomes available within timeout period
    """
    try:
        playwright_queue = get_playwright_queue()
        token = playwright_queue.get(block=True, timeout=timeout)
        print(
            f"🎫 Acquired playwright slot (token: {token}) from queue of len {playwright_queue.len()}"
        )
        return token
    except Exception as e:
        raise TimeoutError(
            f"Failed to acquire playwright slot within {timeout}s: {str(e)}"
        )


def release_playwright_slot(token: int):
    """Release a slot back to the playwright queue.

    Args:
        token: The token ID to release back to the queue
    """
    try:
        playwright_queue = get_playwright_queue()
        playwright_queue.put(token)
        print(
            f"🎫 Released playwright slot (token: {token}) to queue of len {playwright_queue.len()}"
        )
    except Exception as e:
        print(f"⚠️ Error releasing playwright slot (token: {token}): {str(e)}")


def create_fastapi_app(title: str, routers: list):
    """
    Create a FastAPI app with common middleware and database pool setup.

    Args:
        title: The title for the FastAPI app
        routers: List of routers to include in the app

    Returns:
        FastAPI application instance
    """
    from contextlib import asynccontextmanager

    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """FastAPI lifespan - runs once per Modal container"""
        # Startup: Initialize database pool
        logging.info(f"🚀 [{title} startup] Initializing database connection pool...")
        await BenchmarkDatabase.initialize_pool()
        logging.info(
            f"✅ [{title} startup] Database pool ready for concurrent requests"
        )

        yield  # App runs here

        # Shutdown: Close database pool
        logging.info(f"🛑 [{title} shutdown] Closing database connection pool...")
        await BenchmarkDatabase.close_pool()
        logging.info(f"✅ [{title} shutdown] Database pool closed")

    web_app = FastAPI(title=title, lifespan=lifespan)

    web_app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://localhost:3001",
            "https://localhost:3000",
            "https://tryshortcut.ai",
            "https://staging.tryshortcut.ai",
            "https://www.tryshortcut.ai",
            "https://dev.tryshortcut.ai",
            "https://benchmark.shortcut.ai",
        ],
        allow_origin_regex=(
            r"https://[^.]+\.shortcut\.ai$|"  # Matches anything.shortcut.ai
            r"https://shortcut-full[^.]+\.vercel\.app$|"  # Matches shortcut-full*.vercel.app
            r"https://fundamental-ocean[^.]*\.vercel\.app$"  # Matches fundamental-ocean*.vercel.app
        ),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    for router in routers:
        web_app.include_router(router)

    # Setup GCP credentials
    credentials_json = os.environ.get("GCP_CREDENTIALS_JSON", "")
    if credentials_json:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write(credentials_json)
            credentials_path = f.name
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = credentials_path
    else:
        raise Exception("no google credentials json found")

    return web_app


@app.function(
    image=image,
    volumes={"/data": gcp_test_bucket},
    secrets=[gcs_secret],  # For PostgreSQL access
    min_containers=10,  # Keep 10 containers always warm
    max_containers=20,  # Cap maximum containers to avoid runaway scaling
    scaledown_window=600,  # Keep containers alive for 10 minutes after last request
    proxy=proxy,
    timeout=1800,  # 30 minutes timeout to handle large golden diff generation
)
@modal.concurrent(
    max_inputs=100, target_inputs=30
)  # Enable concurrent request handling
@modal.asgi_app()
def benchmark_api():
    """
    Main FastAPI app for benchmark operations (excluding learning/verification endpoints).
    Uses FastAPI's lifespan context manager to initialize DB pool once per container.
    """
    from benchmarking.service.routes.benchmark_routes import benchmark_router
    from benchmarking.service.routes.helper_routes import helper_router
    from benchmarking.service.routes.test_handler_routes import test_handler_router
    from benchmarking.service.routes.visualization_routes import visualization_router

    return create_fastapi_app(
        title="Benchmark API",
        routers=[
            benchmark_router,
            helper_router,
            test_handler_router,
            visualization_router,
        ],
    )


@verification_app.function(
    image=image,
    volumes={"/data": gcp_test_bucket},
    secrets=[gcs_secret],  # For PostgreSQL access
    min_containers=5,  # Keep 5 containers always warm for verification
    max_containers=50,  # Higher max for burst verification loads
    scaledown_window=300,  # Keep containers alive for 5 minutes after last request
    proxy=proxy,
    timeout=1800,  # 30 minutes timeout to handle verification operations
)
@modal.concurrent(
    max_inputs=100, target_inputs=30
)  # Enable concurrent request handling
@modal.asgi_app()
def verification_api():
    """
    Dedicated FastAPI app for learning/verification endpoints (/verify, /verify-with-file).
    This is separated to allow independent scaling and deployment from the main benchmark API.
    """
    from benchmarking.service.routes.learning_routes import learning_router

    return create_fastapi_app(title="Verification API", routers=[learning_router])


@app.function(
    image=image_with_playwright,
    volumes={"/data": gcp_test_bucket},
    secrets=[
        anthropic_secret,
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        gcs_secret,
    ],  # For database access and Playwright automation
    timeout=1800,  # 30 minutes timeout for AI analysis
    min_containers=0,
    max_containers=100,
    proxy=proxy,
)
async def process_golden_diff_for_task(
    task_id: str,
) -> dict:
    """
    Complete golden diff pipeline for a single task using AI analysis:
    1. Read file paths from database
    2. Use Playwright to run ShortcutRunner on dev.tryshortcut.ai
    3. Open initial file and attach golden file
    4. Query AI in ASK mode with Sonnet to analyze differences
    5. Extract last assistant message and update database

    Args:
        task_id: The task ID to process

    Returns:
        Dictionary with 'task_id', 'success', 'golden_diff', and optional 'error'
    """
    from benchmarking.service.agents.golden_diff_agent import run_golden_diff_for_task

    url = "https://dev.tryshortcut.ai"
    cookie = get_cookie(COOKIE_FILE, url)
    if not cookie:
        cookie = await renew_cookie.local(url)

    return await run_golden_diff_for_task(
        task_id, url, cookie, os.getenv("VERCEL_BYPASS_HEADER")
    )


def get_modal_url():
    return (
        f"https://modal.com/apps/shortcut/staging/deployed/shortcut-runner"
        f"?fcId={current_function_call_id()}&activeTab=logs"
    )


@app.function(
    image=image_with_playwright,
    secrets=[
        anthropic_secret,
        vercel_secret,
        better_auth_secret,  # sometimes this may need to fetch cookie, thus need auth secret
        shortcut_secret,
        gcs_secret,  # For GCS and PostgreSQL access
    ],
    volumes={"/data": gcp_test_bucket},
    timeout=6000,  # 100 minutes for long-running tasks
    min_containers=1,
    max_containers=300,
    proxy=proxy,
)
async def run_shortcut(
    task_definition: TaskDefinition,
    url: str | None = None,
    cookie_file: str = COOKIE_FILE,
    report_task_function: str | None = "report_task",
    existing_run_id: str | None = None,
):
    # Directory structure constants
    REQUEST_BASE_DIR = f"/data/task/{task_definition.request_id}"
    TASK_DIR = f"{REQUEST_BASE_DIR}/task_{task_definition.task_id}"

    if not url:
        url = os.environ["SHORTCUT_URL"]

    # Normalize URL to avoid trailing slash issues
    url = url.rstrip("/")

    print(f"🔵 RUNNING SHORTCUT..., {url}")
    """Separate Modal function to handle the heavy Excel processing"""
    # Import dependencies
    from benchmarking.runners.playwright_runner import ShortcutRunner

    cookie = get_cookie(cookie_file, url)
    if not cookie:
        cookie = await renew_cookie.local(url)

    # Run the shortcut.
    DEFAULT_INPUT_FILE = Path(__file__).parent / "empty_file.xlsx"
    supplementary_file_paths = task_definition.reference_data_files or []

    input_file = task_definition.spreadsheet_template_file or DEFAULT_INPUT_FILE
    print(f"🔵 SUPPLEMENTARY FILES..., {supplementary_file_paths}")

    print(f"🔵 RUNNING SHORTCUT..., {task_definition}")

    # Create directory if it doesn't exist
    os.makedirs(REQUEST_BASE_DIR, exist_ok=True)

    # Construct the Modal URL
    modal_url = get_modal_url()

    # Add Modal URL and actual commit ID to the task definition
    task_data = task_definition.model_dump()
    task_data["modal_url"] = modal_url

    with open(
        f"{REQUEST_BASE_DIR}/task_{task_definition.task_id}.json",
        "w",
    ) as f:
        json.dump(task_data, f, indent=2)

    execution_start_time = datetime.now(timezone.utc)
    execution_end_time = None

    # Check if this is a reverify run (existing_run_id provided)
    if existing_run_id:
        print(f"🔵 REVERIFY MODE: Copying outputs from existing run {existing_run_id}")

        # Find the original task by matching the base task ID (without _run_X suffix)
        original_task_id = (
            task_definition.original_task_id
            or task_definition.task_id.split("_run_")[0]
        )

        # Look for existing task directories in the original run
        original_run_dir = f"/data/task/{existing_run_id}"
        if not os.path.exists(original_run_dir):
            raise ValueError(f"Existing run directory not found: {original_run_dir}")

        # Find matching task directory (could have _run_1, _run_2, etc. suffix)
        original_task_dirs = [
            d
            for d in os.listdir(original_run_dir)
            if d.startswith(f"task_{original_task_id}")
            and os.path.isdir(f"{original_run_dir}/{d}")
        ]

        if not original_task_dirs:
            raise ValueError(
                f"No matching task directory found for {original_task_id} in run {existing_run_id}"
            )

        # Use the first matching task directory
        original_task_dir = f"{original_run_dir}/{original_task_dirs[0]}"

        # Create our task directory
        os.makedirs(TASK_DIR, exist_ok=True)

        original_outputs_dir = f"{original_task_dir}/outputs"
        if os.path.exists(original_outputs_dir):
            target_outputs_dir = f"{TASK_DIR}/outputs"
            copied_files = copy_files_modal_safe(
                original_outputs_dir, target_outputs_dir
            )
            print(
                f"🔵 Successfully copied {len(copied_files)} files from {original_outputs_dir} to {target_outputs_dir}"
            )
            if copied_files:
                print(
                    f"🔵 Copied: {', '.join(copied_files[:5])}{' ...' if len(copied_files) > 5 else ''}"
                )
        else:
            print(f"⚠️ Original outputs directory not found: {original_outputs_dir}")

        # Copy the original result JSON if it exists
        original_result_file = None
        result_files = [
            f
            for f in os.listdir(original_run_dir)
            if f.startswith(
                f"task_{original_task_dirs[0].replace('task_', '')}_result.json"
            )
        ]
        if result_files:
            original_result_file = f"{original_run_dir}/{result_files[0]}"
            if os.path.exists(original_result_file):
                with open(original_result_file, "r") as f:
                    original_result_data = json.load(f)

                # Create a result object from the original data
                from benchmarking.type.event import ShortcutRunnerResult

                result = ShortcutRunnerResult(**original_result_data)

                # Save the copied result with new task ID
                with open(
                    f"{REQUEST_BASE_DIR}/task_{task_definition.task_id}_result.json",
                    "w",
                ) as f:
                    json.dump(result.model_dump(), f, indent=2)

                print(f"🔵 Copied result JSON from {original_result_file}")

        if not original_result_file:
            # Create a minimal result if no original result found
            from benchmarking.type.event import ShortcutRunnerResult

            result = ShortcutRunnerResult(
                success=True,
                output_file=f"{TASK_DIR}/outputs/result.xlsx"
                if os.path.exists(f"{TASK_DIR}/outputs")
                else None,
                total_time_ms=0,
                error=None,
                conversation_parts=[],
                share_link="",
            )
            with open(
                f"{REQUEST_BASE_DIR}/task_{task_definition.task_id}_result.json", "w"
            ) as f:
                json.dump(result.model_dump(), f, indent=2)

        print("🔵 REVERIFY MODE: Skipping stage 1, proceeding directly to verification")

        # In reverify mode, we don't have actual execution times
        execution_end_time = datetime.now(timezone.utc)

    else:
        # Normal execution path
        # Initialize runner with existing session
        runner = ShortcutRunner(
            test_url=url,
            session_cookie=cookie,
            vercel_bypass_header=os.getenv("VERCEL_BYPASS_HEADER"),
            video_dir=f"{TASK_DIR}/video",
            record_video=True,
            capture_network=True,
            downloads_path="downloads",
            query_params={
                "model": task_definition.model,
                **(
                    {"agentMode": task_definition.agent_mode}
                    if task_definition.agent_mode
                    else {}
                ),
            },
        )

        # Run the query and track execution timing
        result = await runner.run(
            user_query=task_definition.task_description,
            input_file=str(input_file),
            supplementary_file_paths=supplementary_file_paths,
            output_dir=f"{TASK_DIR}/outputs",
            task_name="simple_run",
            timeout_ms=2700000,  # 45 minutes
        )
        execution_end_time = datetime.now(timezone.utc)

        with open(
            f"{REQUEST_BASE_DIR}/task_{task_definition.task_id}_result.json",
            "w",
        ) as f:
            json.dump(result.model_dump(), f, indent=2)

        # Track benchmark progress
        db = BenchmarkDatabase()
        await safe_track_benchmark(
            db, "stage1", task_definition.request_id, success=result.success
        )

    # Write execution and verifications to Ocean
    ocean_execution_id = None
    try:
        print("🔵 Writing execution and verifications to Ocean...")
        ocean = Ocean()

        # Calculate duration from actual timing or use result's reported duration
        if hasattr(result, "total_time_ms") and result.total_time_ms:
            duration_ms = result.total_time_ms
        elif execution_start_time and execution_end_time:
            # Calculate from our captured times
            execution_start_time = execution_start_time.isoformat()
            execution_end_time = execution_end_time.isoformat()
            duration_ms = (
                execution_end_time - execution_start_time
            ).total_seconds() * 1000
        else:
            duration_ms = None

        # Build execution metadata
        execution_metadata = {
            "modal_url": get_modal_url(),
            "task_description": task_definition.task_description,
        }
        if hasattr(result, "share_link") and result.share_link:
            execution_metadata["share_link"] = result.share_link

        # Add agent trace and model to execution metadata
        agent_trace = AgentTrace(
            agent_name="shortcut",
            model=task_definition.model,
            message_history=result.conversation_parts,
        )

        # Build execution context
        execution_context = {
            "url": url,
            "tags": task_definition.tags if task_definition.tags else [],
            "agent_commit_id": task_definition.agent_commit_id
            if task_definition.agent_commit_id
            else None,
        }

        # Create BenchmarkExecution model
        # Collect all output files created during execution
        output_files = []
        if result.output_file:
            output_files.append(result.output_file)

        # Add task metadata files
        task_json = f"{REQUEST_BASE_DIR}/task_{task_definition.task_id}.json"
        result_json = f"{REQUEST_BASE_DIR}/task_{task_definition.task_id}_result.json"
        output_files.extend([task_json, result_json])

        # Add verification summary if it exists
        if task_definition.golden_file:
            verification_summary = f"{TASK_DIR}/verifications/summary.json"
            output_files.append(verification_summary)

        logging.info(f"Output files to write to Ocean: {output_files}")

        # Create BenchmarkExecution model for the ocean write
        execution = BenchmarkExecution(
            agent_trace=agent_trace,
            benchmark_run_id=task_definition.request_id,
            task_id=task_definition.task_id,
            output_files=output_files,
            code_execution_environment="spreadjs",
            started_at=str(execution_start_time),
            ended_at=str(execution_end_time),
            duration_ms=duration_ms,
            metadata=execution_metadata,
            execution_context=execution_context,
        )

        # Write to Ocean
        created = ocean.executions.create(execution)
        ocean_execution_id = created.id
        print(
            f"🔵 Successfully wrote to Ocean: execution ID {created.id}, no verifications yet"
        )

    except Exception as e:
        print(f"⚠️ Failed to write to Ocean: {e}")
        # Don't fail the entire run if Ocean write fails
        logging.error(f"Ocean write failed: {traceback.format_exc()}", exc_info=True)

    # Stage 2: Check if we need to run validation
    golden_results = []  # Initialize outside the if block for later use
    if task_definition.golden_file:
        golden_handles = []

        if task_definition.programmatic_only:
            print("🔵 Running programmatic validation only (programmatic_only mode)...")
            # For programmatic_only, run unified verification once to get programmatic score
            golden_handles = [
                run_unified_verification.spawn(
                    task_definition=task_definition,
                    stage1_output=result.output_file,
                    url=url,
                    cookie_file=cookie_file,
                    report_task_function=None,  # Don't report twice
                    verifier_run_number=0,
                    ocean_execution_id=ocean_execution_id,
                )
            ]
        else:
            print(
                f"🔵 RUNNING STAGE 2 VALIDATION ({task_definition.num_verification_runs} runs in parallel)..."
            )

            # Create tasks for parallel execution using Modal's spawn
            for trial_number in range(task_definition.num_verification_runs):
                print(
                    f"🔵 Spawning verification {trial_number + 1}/{task_definition.num_verification_runs}..."
                )
                # Use spawn for non-blocking parallel execution
                handle = run_unified_verification.spawn(
                    task_definition=task_definition,
                    stage1_output=result.output_file,
                    url=url,
                    cookie_file=cookie_file,
                    report_task_function=None,  # Don't report twice
                    verifier_run_number=trial_number,
                    ocean_execution_id=ocean_execution_id,
                )
                golden_handles.append(handle)

        # Wait for all validations to complete and get their results
        for handle in golden_handles:
            try:
                result_dict = handle.get()
            except Exception as e:
                print(f"⚠️ Golden validation failed: {e}")
                result_dict = {"status": "failed", "score": None, "reason": None}
            golden_results.append(result_dict)

        # Print scores after all are complete
        for i, golden_result in enumerate(golden_results):
            print(f"🔵 Verification {i + 1} score: {golden_result.get('score', 'N/A')}")

        # Save summary of all verification results
        verification_summary = {
            "num_verification_runs": task_definition.num_verification_runs,
            "results": golden_results,
            "scores": [
                r.get("score") for r in golden_results if r.get("score") is not None
            ],
            "average_score": sum(
                r.get("score", 0) for r in golden_results if r.get("score") is not None
            )
            / len(golden_results)
            if golden_results
            else 0,
        }

        os.makedirs(f"{TASK_DIR}/verifications", exist_ok=True)
        with open(f"{TASK_DIR}/verifications/summary.json", "w") as f:
            json.dump(verification_summary, f, indent=2)

        print(
            f"🔵 ALL GOLDEN VALIDATIONS COMPLETED. Average score: {verification_summary['average_score']:.2f}"
        )

    # Write done file to mark all verifications complete
    with open(f"{TASK_DIR}/done", "w") as f:
        json.dump({"completed_at": datetime.now(timezone.utc).isoformat()}, f)

    if report_task_function:
        modal.Function.from_name("shortcut-event-server", report_task_function).spawn(
            task_definition.request_id, task_definition.task_id
        )

    output_file = result.output_file

    return {"status": "success", "output_file": output_file}


@app.function(
    image=image,
    secrets=[
        anthropic_secret,
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        gcs_secret,
    ],
    volumes={"/data": gcp_test_bucket},
    timeout=6000,  # if it takes longer than this, it's cooked
    min_containers=1,
    max_containers=100,
    proxy=proxy,
)
async def run_longcut(
    run_definition: LongcutRunDefinition,
    cookie_file: str = COOKIE_FILE,
    report_task_function: str | None = "report_task",
):
    run_info = run_definition.model_dump()
    run_info["modal_url"] = get_modal_url()

    """Shallow run a longcut task through AWS."""

    # print benchmark id, task id, and run id to log on separate lines
    logging.info(f"Benchmark ID: {run_definition.benchmark_id}")
    logging.info(f"Task ID: {run_definition.task_id}")
    logging.info(f"Run ID: {run_definition.run_id}")

    # step 1: log into aws
    sts = boto3.client("sts", region_name="us-west-1")
    creds_response = sts.assume_role_with_web_identity(
        RoleArn="arn:aws:iam::411731113094:role/longcut-zweihander-modal-runner",
        RoleSessionName="longcut-zweihander-modal-runner",
        WebIdentityToken=os.getenv("MODAL_IDENTITY_TOKEN"),
    )["Credentials"]
    logging.info("Assumed role with web identity")

    # Convert STS credentials format to boto3 client format
    boto3_creds = {
        "aws_access_key_id": creds_response["AccessKeyId"],
        "aws_secret_access_key": creds_response["SecretAccessKey"],
        "aws_session_token": creds_response["SessionToken"],
    }

    # step 2: input job to sqs and status in ddb (!)
    sqs = boto3.client("sqs", region_name="us-west-1", **boto3_creds)
    sqs.send_message(
        QueueUrl="https://sqs.us-west-1.amazonaws.com/411731113094/longcut-zweihander-sqs.fifo",
        MessageGroupId=run_definition.run_id,
        MessageDeduplicationId=run_definition.run_id,
        MessageBody=json.dumps(
            {
                "files": run_definition.turns[0].files,
                "prompts": [turn.user for turn in run_definition.turns],
            }
        ),
        MessageAttributes={
            "initial_sheet": {
                "DataType": "String",
                "StringValue": run_definition.initial_sheet,
            },
            "be_id": {
                "DataType": "String",
                "StringValue": run_definition.benchmark_id,
            },
            "task_id": {
                "DataType": "String",
                "StringValue": run_definition.task_id,
            },
            "api_url": {
                "DataType": "String",
                "StringValue": run_definition.api_url,
            },
        },
    )
    ddb = boto3.client("dynamodb", region_name="us-west-1", **boto3_creds)
    ddb.put_item(
        TableName="longcut-zweihander-ddb",
        Item={
            "run": {"S": run_definition.run_id},
            "status": {"S": "QUEUED"},
        },
    )

    logging.info(
        "Sent message to SQS and marked job as QUEUED in dynamo, started polling job status"
    )
    running = False
    status = "UNKNOWN"  # Initialize status to prevent NameError

    outdir = f"/data/benchmark_runs/{run_definition.benchmark_id}/{run_definition.task_id}/{run_definition.run_id}"
    os.makedirs(outdir, exist_ok=True)

    # step 3: result will be in proxy - poll every 10 seconds until it's done
    while True:
        try:
            item = ddb.get_item(
                TableName="longcut-zweihander-ddb",
                Key={
                    "run": {"S": run_definition.run_id},
                },
            ).get("Item")

            if item:
                status = item.get("status", {}).get("S")

                if status == "SUCCESS":
                    break
                elif status == "FAILED" or status == "ABANDONED":
                    logging.info(f"Job failed, status: {status}")
                    # Serialize LongcutRunDefinition as metadata.json in run directory
                    run_info["status"] = "FAILED"
                    outdir = f"/data/benchmark_runs/{run_definition.benchmark_id}/{run_definition.task_id}/{run_definition.run_id}"
                    os.makedirs(outdir, exist_ok=True)
                    with open(f"{outdir}/metadata.json", "w") as f:
                        f.write(json.dumps(run_info, indent=2, default=str))

                    # Track benchmark failure
                    db = BenchmarkDatabase()
                    await safe_track_benchmark(
                        db, "stage1", run_definition.benchmark_id, success=False
                    )

                    raise Exception(f"Job failed, status: {status}")
                elif status == "QUEUED":
                    wait_time = (
                        datetime.now(timezone.utc) - run_definition.timestamp
                    ).total_seconds()
                    logging.info(
                        f"Job awaiting worker, total wait approx. {wait_time:.1f} seconds"
                    )
                elif (status == "RUNNING" or status == "DEQUEUED") and not running:
                    # first time running just for log purposes
                    running = True
                    logging.info("Job running now (DEQUEUED or RUNNING)")
        except Exception as e:
            logging.info(f"Job error occurred, last known status: {status}, error: {e}")
            run_info["status"] = "FAILED"
            os.makedirs(outdir, exist_ok=True)
            with open(f"{outdir}/metadata.json", "w") as f:
                f.write(json.dumps(run_info, indent=2, default=str))
            raise Exception(
                f"Job error occurred, last known status: {status}, error: {e}"
            )

        await asyncio.sleep(10)

    elapsed = datetime.now(timezone.utc) - run_definition.timestamp
    logging.info(f"Job finished after {elapsed} seconds, status: {status}")
    run_info["status"] = "SUCCESS"
    run_info["elapsed"] = elapsed.total_seconds()
    with open(f"{outdir}/metadata.json", "w") as f:
        f.write(json.dumps(run_info, indent=2, default=str))

    # Track benchmark success
    db = BenchmarkDatabase()
    await safe_track_benchmark(db, "stage1", run_definition.benchmark_id, success=True)

    # step 4: wrap up the test and check for golden validation; output is at
    #         located at gs://shortcut_bg_task/benchmark_runs/{BENCHMARK_ID}/{TASK_ID}/{RUN_ID}/output.xlsx
    if (
        not run_definition.golden_file
        or not run_definition.num_verification_runs
        or run_definition.num_verification_runs == 0
    ):
        return {"status": "success", "output_file": f"{outdir}/output.xlsx"}

    logging.info(
        f"Spawning {run_definition.num_verification_runs} verification agents for run {run_definition.run_id}"
    )

    verification_results = []
    verification_id = f"{uuid.uuid4().hex[:8]}_vf_{run_definition.timestamp.strftime('%Y%m%d_%H%M%S')}"

    for v in range(run_definition.num_verification_runs):
        verification_results.append(
            run_unified_verification.spawn(
                run_definition=run_definition,
                stage1_output=f"{outdir}/output.xlsx",  # Will use stage1_dir/output.xlsx for longcut
                stage1_dir=outdir,
                stage1_runid=run_definition.run_id,
                url=run_definition.api_url,
                cookie_file=cookie_file,
                report_task_function=None,  # Don't report twice
                verifier_run_number=v,
                verifier_id=verification_id,
            )
        )

    # step 5: return
    return {"status": "success", "output_file": f"{outdir}/output.xlsx"}


@app.function(
    image=image_with_playwright,
    secrets=[
        anthropic_secret,
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        gcs_secret,
        LANGSMITH_SECRET,
    ],
    volumes={"/data": gcp_test_bucket},
    timeout=3900,  # 65 minutes for long-running tasks
    min_containers=1,
    max_containers=100,
    proxy=proxy,
)
async def run_unified_verification(
    # Common parameters
    stage1_output: str | None,
    url: str | None = None,
    cookie_file: str = COOKIE_FILE,
    report_task_function: str | None = "report_task",
    verifier_run_number: int = 0,
    # Parameters for TaskDefinition (shortcut)
    task_definition: TaskDefinition | None = None,
    # Parameters for LongcutRunDefinition (longcut)
    run_definition: LongcutRunDefinition | None = None,
    stage1_dir: str | None = None,
    stage1_runid: str | None = None,
    verifier_id: str = "",
    ocean_execution_id: str | None = None,
):
    """
    Unified verification function for both shortcut and longcut runs.
    Combines logic from run_golden_validation and longcut_verification.
    """
    import re
    from datetime import datetime, timezone

    from benchmarking.runners.playwright_runner import ShortcutRunner
    from benchmarking.type.event import ShortcutRunnerResult

    # Determine which type of run this is
    is_longcut = run_definition is not None
    is_shortcut = task_definition is not None

    if not is_longcut and not is_shortcut:
        raise ValueError("Either task_definition or run_definition must be provided")

    if is_longcut and is_shortcut:
        raise ValueError("Cannot provide both task_definition and run_definition")

    db = BenchmarkDatabase()

    # Setup directory structure based on run type
    if is_shortcut:
        REQUEST_BASE_DIR = f"/data/task/{task_definition.request_id}"
        TASK_DIR = f"{REQUEST_BASE_DIR}/task_{task_definition.task_id}"
        VERIFICATION_DIR = (
            f"{TASK_DIR}/verifications/verification_{verifier_run_number}"
        )
        os.makedirs(VERIFICATION_DIR, exist_ok=True)

        # Write verification task metadata for shortcut
        verification_modal_url = get_modal_url()
        verification_task_data = {
            "modal_url": verification_modal_url,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        with open(f"{VERIFICATION_DIR}/task.json", "w") as f:
            json.dump(verification_task_data, f, indent=2)

    else:  # is_longcut
        # Verify AWS for longcut
        sts = boto3.client("sts", region_name="us-west-1")
        creds_response = sts.assume_role_with_web_identity(
            RoleArn="arn:aws:iam::411731113094:role/longcut-zweihander-modal-runner",
            RoleSessionName="longcut-zweihander-modal-runner",
            WebIdentityToken=os.getenv("MODAL_IDENTITY_TOKEN"),
        )["Credentials"]
        logging.info("Assumed role with web identity")

        boto3_creds = {
            "aws_access_key_id": creds_response["AccessKeyId"],
            "aws_secret_access_key": creds_response["SecretAccessKey"],
            "aws_session_token": creds_response["SessionToken"],
        }

        ddb = boto3.client("dynamodb", region_name="us-west-1", **boto3_creds)

        # Check DynamoDB status for longcut
        try:
            response = ddb.get_item(
                TableName="longcut-zweihander-ddb",
                Key={"run": {"S": stage1_runid}},
            )

            if "Item" not in response:
                print(
                    f"Run ID {stage1_runid} not found in DynamoDB, cannot start verification"
                )
                return {
                    "status": "error",
                    "message": f"Run ID {stage1_runid} not found",
                }

            status = response.get("Item").get("status").get("S")

            if status != "SUCCESS":
                print(
                    f"Run ID {stage1_runid} is not finished, cannot start verification"
                )
                return {
                    "status": "error",
                    "message": f"Run ID {stage1_runid} is not finished (found) {status}",
                }
        except Exception as e:
            print(f"Failed to find DynamoDB entry for run {stage1_runid}: {e}")
            return {
                "status": "error",
                "message": f"Failed to update DynamoDB: {str(e)}",
            }

        logging.info("Found verifiable run in DynamoDB; writing log info")

        vf_run = f"{verifier_id}_{verifier_run_number}"
        VERIFICATION_DIR = f"{stage1_dir}/{vf_run}"
        os.makedirs(VERIFICATION_DIR, exist_ok=True)

        logging.info(f"Stage 1 directory: {stage1_dir}")
        logging.info(f"Stage 1 run ID: {stage1_runid}")
        logging.info(f"Verifier run number: {verifier_run_number}")
        logging.info(f"Verifier ID: {verifier_id}")
        logging.info(f"Verification directory: {VERIFICATION_DIR}")

    # Common setup
    if not url:
        url = os.environ["SHORTCUT_URL"]
    url = url.rstrip("/")

    print(f"running verification with url: {url} for longcut: {is_longcut}")

    cookie = get_cookie(cookie_file, url)
    if not cookie and is_shortcut:
        cookie = await renew_cookie.local(url)

    # Build the golden validation query
    if is_shortcut:
        task_description = task_definition.task_description
        golden_file = task_definition.golden_file
        golden_diff = task_definition.golden_diff
        golden_query_param = task_definition.golden_query
        original_task_id = task_definition.original_task_id
        programmatic_only = task_definition.programmatic_only
        verification_script_path = task_definition.verification_script_path
        spreadsheet_template_file = task_definition.spreadsheet_template_file
        request_id = task_definition.request_id
        task_id = task_definition.task_id
        tags = task_definition.tags
        model = "claude-sonnet-4-20250514"
        trial_number = task_definition.trial_number
        num_verification_runs = task_definition.num_verification_runs
        reference_data_files = task_definition.reference_data_files
    else:  # is_longcut
        # Extract from longcut run definition
        task_description = ""
        if run_definition.turns and len(run_definition.turns) > 0:
            task_description = run_definition.turns[0].user

        golden_file = run_definition.golden_file
        golden_diff = run_definition.golden_diff
        golden_query_param = run_definition.golden_query
        original_task_id = run_definition.task_id
        programmatic_only = run_definition.programmatic_only  # Now supported in longcut
        verification_script_path = None  # Longcut doesn't have this
        spreadsheet_template_file = (
            f"/data/benchmarks/ten_tests/{original_task_id}/"
            + run_definition.initial_sheet
        )
        request_id = run_definition.benchmark_id
        task_id = run_definition.run_id
        tags = run_definition.tags
        model = "claude-sonnet-4-20250514"  # Hardcoded for longcut
        trial_number = run_definition.run_index
        num_verification_runs = run_definition.num_verification_runs

        # Collect reference files from turns
        reference_data_files = []
        for turn in run_definition.turns:
            reference_data_files.extend(turn.files)

    # Check if golden_query is complete or needs building
    if golden_query_param and golden_query_param.strip().startswith("Compare"):
        golden_query = golden_query_param
    else:
        golden_query = create_golden_validation_prompt(
            task_description=task_description
            if task_description
            else f"Task {original_task_id}",
            golden_diff=golden_diff,
            golden_query=golden_query_param,
        )

    # Spawn programmatic validation (fire-and-forget)
    print(
        "spawing programmatic validation on",
        stage1_output,
        golden_file,
        spreadsheet_template_file,
    )
    if stage1_output and golden_file:
        if is_shortcut:
            print(f"🔵 Spawning programmatic validation for task '{task_id}'...")
            modal.Function.from_name(
                SHORTCUT_RUNNER_APP_NAME, "run_programmatic_verification"
            ).spawn(
                task_definition=task_definition,
                output_file=stage1_output,
                input_file=spreadsheet_template_file,
                url=url,
            )
        else:  # is_longcut
            # For longcut runs, create a TaskDefinition for programmatic verification
            # Note: Longcut always runs programmatic verification if golden_file exists
            print(
                f"🔵 Spawning programmatic validation for longcut task '{task_id}'..."
            )

            # Create a TaskDefinition from longcut parameters
            from benchmarking.type.event import TaskDefinition as TD

            temp_task_def = TD(
                request_id=request_id,
                original_task_id=original_task_id,
                task_description=task_description
                if task_description
                else f"Task {original_task_id}",
                task_id=task_id,
                trial_number=trial_number,
                num_verification_runs=num_verification_runs,
                spreadsheet_template_file=spreadsheet_template_file,
                reference_data_files=reference_data_files,
                model=model,
                tags=tags,
                golden_file=golden_file,
                golden_query=golden_query_param,
                golden_diff=golden_diff,
                programmatic_only=programmatic_only,
            )

            modal.Function.from_name(
                SHORTCUT_RUNNER_APP_NAME, "run_programmatic_verification"
            ).spawn(
                task_definition=temp_task_def,
                output_file=f"{stage1_dir}/output.xlsx",  # Longcut output location
                input_file=spreadsheet_template_file,
                url=url,
            )

    # Run agentic golden validation (unless programmatic_only mode)
    if stage1_output and not programmatic_only:
        # Initialize runner with appropriate mode
        runner = ShortcutRunner(
            test_url=url,
            session_cookie=cookie,
            vercel_bypass_header=os.getenv("VERCEL_BYPASS_HEADER"),
            video_dir=f"{VERIFICATION_DIR}/video",
            record_video=True,
            capture_network=True,
            downloads_path="downloads",
            query_params={
                "mode": "benchmark-verification",
                "model": "claude-sonnet-4-20250514",
            },
        )

        # Determine supplementary files path
        if is_longcut:
            supplementary_files = [golden_file] if golden_file else []
            input_file = f"{stage1_dir}/output.xlsx"
            task_name = "longcut_verification"
        else:
            supplementary_files = [golden_file] if golden_file else []
            input_file = stage1_output
            task_name = "golden_validation"

        result = await runner.run(
            user_query=golden_query,
            input_file=input_file,
            supplementary_file_paths=supplementary_files,
            output_dir=f"{VERIFICATION_DIR}/outputs"
            if is_shortcut
            else VERIFICATION_DIR,
            task_name=task_name,
            timeout_ms=1800000,  # 30 minutes
        )
    elif programmatic_only:
        # Skip agentic validation for programmatic_only mode
        print("🔵 SKIPPING AGENTIC VERIFICATION (programmatic_only=True)")
        result = ShortcutRunnerResult(
            success=True,
            output_file=stage1_output,
            total_time_ms=0,
            error=None,
            conversation_parts=[],
            share_link="",
        )
    else:
        result = ShortcutRunnerResult(
            success=False,
            output_file=None,
            total_time_ms=0,
            error="Stage 1 output file not available",
            conversation_parts=[],
            share_link="",
        )

    # Parse score from conversation (skip if programmatic_only for shortcut)
    if not programmatic_only and result.conversation_parts:
        conversation_text = " ".join(
            str(msg.get("content", "")) for msg in result.conversation_parts
        )

        score_matches = list(
            re.finditer(r"\[SCORE:\s*(\d+(?:\.\d+)?)/10\]", conversation_text)
        )
        reason_matches = list(re.finditer(r"\[REASON:\s*([^\]]+)\]", conversation_text))

        if score_matches:
            last_score_match = score_matches[-1]
            result.golden_score = float(last_score_match.group(1))
            print(f"🔵 GOLDEN SCORE..., {result.golden_score}")

        if reason_matches:
            last_reason_match = reason_matches[-1]
            reason_text = last_reason_match.group(1).strip()
            if reason_text != "one sentence explanation":
                result.golden_reason = reason_text
                print(f"🔵 GOLDEN REASON..., {result.golden_reason}")
    elif programmatic_only:
        logging.info("Programmatic-only mode: skipping agentic score parsing")
    else:
        logging.warning("No conversation parts found in verification result")

    # Save score to database
    if not programmatic_only:
        try:
            score_data = ScoreDataPoint(
                request_id=request_id,
                original_task_id=original_task_id,
                task_description=task_description
                if task_description
                else f"Task {original_task_id}",
                task_id=task_id,
                trial_number=trial_number,
                num_verification_runs=num_verification_runs,
                spreadsheet_template_file=spreadsheet_template_file,
                reference_data_files=reference_data_files,
                model=model,
                tags=tags,
                golden_file=golden_file,
                golden_query=golden_query_param,
                golden_diff=golden_diff,
                score=result.golden_score
                if hasattr(result, "golden_score") and result.golden_score
                else -1,
                timestamp=run_definition.timestamp
                if is_longcut
                else datetime.now(timezone.utc),
                execution_time_ms=int(result.total_time_ms)
                if result.total_time_ms
                else None,
                target_url=url,
                golden_reason=result.golden_reason
                if hasattr(result, "golden_reason")
                else None,
                verifier_run_number=verifier_run_number,
                metadata={"longcut_run": True, "original_run_id": task_id}
                if is_longcut
                else {},
            )

            await db.save_score(score_data=score_data)
            print(
                f"🔵 SAVED SCORE TO DATABASE, task: {original_task_id}, score: {score_data.score}"
            )

            # Write verification to Ocean
            try:
                ocean = Ocean()

                # Query Ocean to find the trace_id for this execution
                executions = ocean.executions.get(
                    execution_id=ocean_execution_id,
                )

                if executions:
                    # Build comprehensive metadata from ScoreDataPoint fields
                    # that aren't already first-level attributes in VerificationResult
                    verification_metadata = {
                        # From TaskDefinition (required fields)
                        "task_description": score_data.task_description,
                        "trial_number": score_data.trial_number,
                        "num_verification_runs": score_data.num_verification_runs,
                        "spreadsheet_template_file": score_data.spreadsheet_template_file,
                        "reference_data_files": score_data.reference_data_files,
                        "tags": score_data.tags,
                        "programmatic_only": score_data.programmatic_only,
                        # From TaskDefinition (optional fields - may be None)
                        "agent_commit_id": score_data.agent_commit_id,
                        "agent_mode": score_data.agent_mode,
                        "golden_file": score_data.golden_file,
                        "golden_query": score_data.golden_query,
                        "golden_diff": score_data.golden_diff,
                        "verification_script_path": score_data.verification_script_path,
                        # From ScoreDataPoint
                        "verifier_run_number": score_data.verifier_run_number,
                        "target_url": score_data.target_url,
                        "annotated_output_file": score_data.annotated_output_file,
                    }

                    # Merge with existing metadata from score_data if present
                    if score_data.metadata:
                        verification_metadata.update(score_data.metadata)

                    # Create verification object using simple format like conftest.py
                    verification = VerificationResult(
                        verification_id=f"verification_{task_id}_{request_id}_{verifier_run_number}_{uuid.uuid4().hex[:8]}",
                        task_id=task_id,
                        benchmark_run_id=request_id,
                        type="agent",
                        verifier_trace=AgentTrace(
                            id=f"verifier_trace_{task_id}_{request_id}_{verifier_run_number}_{uuid.uuid4().hex[:8]}",
                            agent_name="verifier",
                            trace_id=f"trace_{uuid.uuid4().hex[:16]}",
                            message_history=result.conversation_parts,
                            model=score_data.model,
                        ),
                        score=score_data.score,
                        reason=score_data.golden_reason,
                        ended_at=str(score_data.timestamp),
                        duration_ms=score_data.execution_time_ms,
                        metadata=verification_metadata,
                    )

                    # Add verification to the execution with optional timing/metadata updates
                    ocean.executions.add_verifications(
                        ocean_execution_id,
                        verifications=[verification],
                    )
                    print(
                        f"🔵 Successfully added agent verification {verification.verification_id} to Ocean for execution_id {ocean_execution_id}"
                    )
                else:
                    print(
                        f"⚠️ No execution found in Ocean for execution_id={ocean_execution_id}"
                    )

            except Exception:
                logging.error(
                    f"Failed to write verification to Ocean: {traceback.format_exc()}"
                )
                # Don't fail the entire verification if Ocean write fails

        except Exception as e:
            print(f"⚠️ Failed to save score to database: {e}")
    else:
        print("🔵 Programmatic-only mode: skipping agentic score save")

    # Save result JSON
    with open(f"{VERIFICATION_DIR}/result.json", "w") as f:
        json.dump(result.model_dump(), f, indent=2, default=str)

    # Track verification completion (skip for programmatic-only)
    if not programmatic_only:
        benchmark_run_id = request_id if is_shortcut else run_definition.benchmark_id
        await safe_track_benchmark(db, "verification", benchmark_run_id)

    # Handle longcut-specific DynamoDB updates
    if is_longcut:
        score_value = (
            result.golden_score
            if hasattr(result, "golden_score") and result.golden_score is not None
            else -1
        )

        ddb.put_item(
            TableName="longcut-zweihander-ddb",
            Item={
                "run": {"S": vf_run},
                f"vf{verifier_run_number}": {"S": "FINISHED"},
                "score": {"N": str(score_value)},
            },
        )

        # Serialize metadata for longcut
        run_data = run_definition.model_dump()
        run_data["score"] = score_value
        run_data["reason"] = (
            result.golden_reason
            if hasattr(result, "golden_reason") and result.golden_reason
            else None
        )

        with open(f"{VERIFICATION_DIR}/metadata.json", "w") as f:
            json.dump(run_data, f, indent=2, default=str)

        # Import completed benchmark run to Ocean
        retrieve_longcut_benchmark(
            bucket_name="shortcut_bg_task",
            benchmark_id=run_definition.benchmark_id,
            project="longcut-benchmark",
            dry_run=False,
            local=False,
        )
        print(
            f"🔵 Imported completed benchmark run to Ocean: {run_definition.benchmark_id}"
        )

    # Report task completion for shortcut
    if is_shortcut and report_task_function:
        modal.Function.from_name("shortcut-event-server", report_task_function).spawn(
            request_id, f"{task_id}_golden"
        )

    return {
        "status": "success",
        "score": result.golden_score if hasattr(result, "golden_score") else None,
        "reason": result.golden_reason if hasattr(result, "golden_reason") else None,
    }


@app.function(
    image=image_with_playwright,
    secrets=[vercel_secret, better_auth_secret, shortcut_secret],
    volumes={"/data": gcp_test_bucket},
)
async def renew_cookie(
    url: str,
    record_video: bool = False,
):
    """Renew the cookie for the given shortcut url."""
    # Import dependencies
    print(f"🔵 RENEWING COOKIE..., {url}")
    from benchmarking.runners.fetch_cookie import get_better_auth_cookie

    if record_video:
        video_dir = "/data/metadata/cookie/video"
        Path(video_dir).mkdir(parents=True, exist_ok=True)
    else:
        video_dir = None

    cookie = await get_better_auth_cookie(
        login_url=url,
        vercel_bypass_header=os.getenv("VERCEL_BYPASS_HEADER"),
        auth_email=os.getenv("BETTER_AUTH_EMAIL"),
        auth_password=os.getenv("BETTER_AUTH_PASSWORD"),
        video_dir=video_dir,
    )
    if not cookie:
        raise Exception(f"Failed to get better auth cookie for url: {url}")

    cookie_data = {}
    if Path(COOKIE_FILE).exists():
        with open(COOKIE_FILE, "r") as f:
            cookie_data = json.load(f)
    cookie_data[url] = cookie

    path = Path(COOKIE_FILE).parent
    path.mkdir(parents=True, exist_ok=True)

    with open(path / "cookie.json", "w") as f:
        json.dump(cookie_data, f, indent=2)

    return cookie


@app.function(
    image=image,
    secrets=[
        anthropic_secret,
        gcs_secret,
    ],
    volumes={"/data": gcp_test_bucket},
    timeout=1800,  # 30 minutes max for comparison
    proxy=proxy,
)
async def run_programmatic_verification(
    task_definition: TaskDefinition,
    output_file: str,
    input_file: str | None = None,
    url: str | None = None,
):
    """Run unified programmatic verification"""
    from benchmarking.programmatic_verification.tests.verify_benchmark_run import (
        get_task_metadata,
    )
    from benchmarking.programmatic_verification.verifier_definitions.verifier_accuracy import (
        verify as verify_accuracy,
    )
    from benchmarking.programmatic_verification.verifier_definitions.verifier_spreadsheetbench import (
        verify as verify_spreadsheetbench,
    )

    if not task_definition.golden_file or not output_file:
        raise ValueError(
            "Golden file and output file are required for programmatic verification"
        )

    # Use the input file from task_definition if not provided
    if not input_file:
        # Use the spreadsheet_template_file from task_definition
        input_file = task_definition.spreadsheet_template_file

    # Initialize database once
    db = BenchmarkDatabase()

    try:
        metadata = {}
        annotated_output_file_path = None
        # Run the unified verification (handles both script and fallback internally)
        if any("spreadsheet_benchmark" in tag for tag in task_definition.tags):
            cleaned_task_id = task_definition.original_task_id.replace(
                "spreadsheet_bench_", ""
            )
            try:
                task_metadata = get_task_metadata(cleaned_task_id)
            except Exception:
                print(f"failed to retrieve task metadata for {cleaned_task_id}")
            print(f"🔵 got task metadata for {cleaned_task_id}: {task_metadata}")
            score = verify_spreadsheetbench(
                input_path=input_file,
                golden_path=task_definition.golden_file,
                agent_path=output_file,
                task_metadata=task_metadata,
                color_output=True,
            )
            verification_type = "spreadsheet_benchmark_verification"
            # Check if score is None before multiplying (can be None if verification fails)
            if score is not None:
                score = score * 10
            else:
                score = -1  # Task cannot be verified, assign 0 score

            # the colored output is saved in the same directory as output_file
            output_dir = os.path.dirname(output_file)
            annotated_output_file_path = os.path.join(
                output_dir, "output_colored_spreadsheetbench.xlsx"
            )
        else:
            # Use accuracy verifier with colored output
            score = verify_accuracy(
                input_path=input_file,
                golden_path=task_definition.golden_file,
                agent_path=output_file,
                color_output=True,
            )
            # verify_accuracy returns 0-1 scale, convert to 0-10
            # But it can return None if verification fails (e.g., no detected diffs)
            if score is not None:
                score = score * 10
            else:
                score = -1  # Task cannot be verified, assign 0 score
            verification_type = "accuracy_verification"

            # The colored output is saved in the same directory as output_file
            output_dir = os.path.dirname(output_file)
            annotated_output_file_path = os.path.join(
                output_dir, "output_colored_accuracy.xlsx"
            )

        if annotated_output_file_path and Path(annotated_output_file_path).exists():
            try:
                summarize_score_handle = modal.Function.from_name(
                    SHORTCUT_RUNNER_APP_NAME, "summarize_programmatic_score"
                )
                call = summarize_score_handle.spawn(
                    output_file=annotated_output_file_path,
                    golden_file=task_definition.golden_file,
                    task_definition=task_definition,
                )
                details, details_share_link = call.get(
                    timeout=900
                )  # 15 minutes timeout
                if details:
                    metadata["programmatic_details"] = details
                    metadata["details_share_link"] = details_share_link
            except Exception as e:
                logging.error(f"Failed to summarize programmatic score: {e}")

        # Save score to database using the new programmatic scores table
        score_data = ScoreDataPoint(
            **task_definition.model_dump(),
            score=score,  # run_task_verifier already returns 0-10 scale
            timestamp=datetime.now(timezone.utc),
            execution_time_ms=None,
            target_url=url,
            golden_reason=f"Programmatic verification: {task_definition.original_task_id}",
            verifier_run_number=0,
            annotated_output_file=annotated_output_file_path,
            metadata={
                "output_file": output_file,
                "input_file": input_file,
                "verification_method": verification_type,
                "test_id": task_definition.original_task_id,
                **metadata,
            },
        )
        await db.save_programmatic_score(
            score_data=score_data,
            verification_type=verification_type,  # Use the actual verification type from run_task_verifier
        )

        # Write programmatic verification to Ocean
        try:
            ocean = Ocean()

            # Query Ocean to find the execution for this task
            executions = ocean.executions.query(
                benchmark_run_id=task_definition.request_id,
                task_id=task_definition.task_id,
                limit=1,
            )

            if executions and len(executions) > 0:
                ocean_execution_id = executions[0].id

                # Build comprehensive metadata for programmatic verification
                verification_metadata = {
                    # From TaskDefinition (required fields)
                    "task_description": score_data.task_description,
                    "trial_number": score_data.trial_number,
                    "num_verification_runs": score_data.num_verification_runs,
                    "spreadsheet_template_file": score_data.spreadsheet_template_file,
                    "reference_data_files": score_data.reference_data_files,
                    "model": score_data.model,
                    "tags": score_data.tags,
                    "programmatic_only": score_data.programmatic_only,
                    # From TaskDefinition (optional fields - may be None)
                    "agent_commit_id": score_data.agent_commit_id,
                    "agent_mode": score_data.agent_mode,
                    "golden_file": score_data.golden_file,
                    "golden_query": score_data.golden_query,
                    "golden_diff": score_data.golden_diff,
                    "verification_script_path": score_data.verification_script_path,
                    # From ScoreDataPoint - programmatic specific
                    "verifier_run_number": score_data.verifier_run_number,
                    "target_url": score_data.target_url,
                    "annotated_output_file": score_data.annotated_output_file,
                    "verification_method": verification_type,
                    "output_file": output_file,
                    "input_file": input_file,
                }

                # Merge with existing metadata from score_data if present
                if score_data.metadata:
                    verification_metadata.update(score_data.metadata)

                # Create new programmatic verification
                verification = VerificationResult(
                    verification_id=f"verification_prog_{task_definition.task_id}_{task_definition.request_id}_{uuid.uuid4().hex[:8]}",
                    task_id=task_definition.task_id,
                    benchmark_run_id=task_definition.request_id,
                    type="programmatic",
                    score=score_data.score,
                    reason=score_data.golden_reason,
                    ended_at=str(score_data.timestamp),
                    duration_ms=score_data.execution_time_ms,
                    metadata=verification_metadata,
                )

                # Add verification to existing ones (placeholder method)
                ocean.executions.add_verifications(ocean_execution_id, [verification])
                print(
                    f"🔵 Successfully wrote programmatic verification {verification.verification_id} to Ocean for execution_id {ocean_execution_id}"
                )
            else:
                print(
                    f"⚠️ No execution found in Ocean for benchmark_run_id={task_definition.request_id}, task_id={task_definition.task_id}"
                )

        except Exception:
            print(
                f"Failed to write programmatic verification to Ocean: {traceback.format_exc()}"
            )
            # Don't fail the entire verification if Ocean write fails

        print(
            f"Saved programmatic verification score {score:.2f} for task {task_definition.original_task_id} (type: {verification_type})"
        )

        # Track programmatic completion
        await safe_track_benchmark(db, "programmatic", task_definition.request_id)

        return score / 10.0  # Return as 0-1 scale for consistency with old function

    except Exception as e:
        logging.error(f"Failed to run programmatic verification: {e}")
        raise


@app.function(
    image=image_with_playwright,
    volumes={"/data": gcp_test_bucket},
    secrets=[
        anthropic_secret,
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        gcs_secret,
    ],
    timeout=1800,
    min_containers=0,
    max_containers=100,
    proxy=proxy,
)
async def summarize_programmatic_score(
    output_file: str, golden_file: str, task_definition: TaskDefinition
) -> tuple[str, str]:
    """
    Use shortcut runner to summarize the differences between the output and golden file.
    Args:
        output_file: The output file to summarize
        golden_file: The golden file to summarize
        task_definition: The task definition

    Returns:
        The summarized differences, share link
    """
    from benchmarking.service.agents.programmatic_diff_agent import (
        run_programmatic_diff_summary,
    )

    url = os.environ.get("SHORTCUT_URL", "https://dev.tryshortcut.ai")
    cookie = get_cookie(COOKIE_FILE, url)
    if not cookie:
        cookie = await renew_cookie.local(url)

    result = await run_programmatic_diff_summary(
        output_file,
        golden_file,
        task_definition,
        url,
        cookie,
        os.getenv("VERCEL_BYPASS_HEADER"),
    )

    # Lazy import to work around Modal limitation that this file is imported
    # during deployment, before fundamental_ocean is installed
    # TODO: Figure out a better way to handle this
    from fundamental_ocean.analyze.kraken_client import KrakenAgentClient

    kraken_client = KrakenAgentClient()
    kraken_client_result = kraken_client.task_process(
        benchmark_run_id=task_definition.request_id,
        task_id=task_definition.original_task_id,
    )
    # TODO: Figure out where to move summary process
    kraken_client.summary_process(
        benchmark_run_id=task_definition.request_id,
    )

    return result


def create_golden_validation_prompt(
    task_description: str,
    golden_diff: str | None = None,
    golden_query: str | None = None,
) -> str:
    """
    Create a standardized golden validation prompt for benchmark verification.

    Args:
        task_description: The original user request/task description
        golden_diff: Optional description of differences between input and golden file
        golden_query: Optional additional grading instructions

    Returns:
        Formatted prompt string for golden validation
    """
    prompt = f"""Compare the output against the attached reference file to score how well it addresses this request.
The original user request: '{task_description}'."""

    if golden_diff:
        prompt += f"\nThe main differences between the input and golden file is: {golden_diff}"

    if golden_query:
        prompt += f"\nYou should additionally consider the following grading instructions: {golden_query}"

    return prompt


def get_cookie(cookie_file: str, url: str) -> str | None:
    if not Path(cookie_file).exists():
        return None
    with open(cookie_file, "r") as f:
        cookie_data = json.load(f)

    # Check if this is a preview deployment
    parsed_url = urlparse(url)
    if parsed_url.hostname and (
        parsed_url.hostname.endswith("fundamental.vercel.app")
        or parsed_url.hostname.endswith("jeremy-benchmark.vercel.app")
        or parsed_url.hostname.endswith("dev.tryshortcut.ai")
        or parsed_url.hostname.endswith("shortcut.ai")
    ):
        # Use staging cookie for preview deployments
        cookie = cookie_data.get("https://staging.tryshortcut.ai")
    else:
        cookie = cookie_data.get(url)

    if not cookie:
        return None
    return cookie


# Copy outputs directory if it exists - using Modal-safe file copying
def copy_files_modal_safe(source_dir, target_dir):
    """Copy files using Modal-compatible method like in test_handler_routes.py"""
    if not os.path.exists(source_dir):
        return []

    os.makedirs(target_dir, exist_ok=True)
    copied_files = []

    try:
        for item in os.listdir(source_dir):
            source_path = os.path.join(source_dir, item)
            target_path = os.path.join(target_dir, item)

            try:
                if os.path.isfile(source_path):
                    # Use the proven Modal pattern from test_handler_routes.py
                    with open(source_path, "rb") as source_f:
                        with open(target_path, "wb") as target_f:
                            shutil.copyfileobj(source_f, target_f)
                    copied_files.append(item)
                elif os.path.isdir(source_path):
                    # Recursively copy subdirectories
                    sub_copied = copy_files_modal_safe(source_path, target_path)
                    copied_files.extend([f"{item}/{f}" for f in sub_copied])
            except (OSError, PermissionError) as e:
                print(f"⚠️ Failed to copy {item}: {e}")
                continue

    except Exception as e:
        print(f"⚠️ Error accessing source directory {source_dir}: {e}")

    return copied_files
