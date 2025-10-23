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

# Ocean SDK imports for writing executions and verifications
from fundamental_ocean import Ocean
from fundamental_ocean.models import AgentTrace, BenchmarkExecution
from modal import current_function_call_id

from benchmarking.service.constants import (
    MAX_CONCURRENT_QUERIES,
    SHORTCUT_RUNNER_APP_NAME,
)
from benchmarking.service.database import BenchmarkDatabase, safe_track_benchmark
from benchmarking.service.utils import compute_average_programmatic_score
from benchmarking.type.event import LongcutRunDefinition, TaskDefinition

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger(__name__)

COOKIE_FILE = "/data/metadata/cookie/cookie.json"
BASE_QUEUE_NAME = "runner-q"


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


def initialize_playwright_queue_impl():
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

    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    web_app = FastAPI(title=title)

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


def create_benchmark_api():
    """
    Main FastAPI app for benchmark operations (excluding learning/verification endpoints).
    Uses FastAPI's lifespan context manager to initialize DB pool once per container.
    """
    from benchmarking.service.api.v1.router import v1_router
    from benchmarking.service.routes.benchmark_routes import benchmark_router
    from benchmarking.service.routes.helper_routes import helper_router
    from benchmarking.service.routes.new_benchmark_routes import (
        new_benchmark_router,
    )
    from benchmarking.service.routes.test_handler_routes import test_handler_router
    from benchmarking.service.routes.visualization_routes import visualization_router

    return create_fastapi_app(
        title="Benchmark API",
        routers=[
            benchmark_router, # Legacy route
            new_benchmark_router,
            helper_router,
            test_handler_router,
            visualization_router,
            v1_router,  # New v1 REST API (includes all /v1/* endpoints)
        ],
    )


def create_verification_api():
    """
    Dedicated FastAPI app for learning/verification endpoints (/verify, /verify-with-file).
    This is separated to allow independent scaling and deployment from the main benchmark API.
    """
    from benchmarking.service.routes.learning_routes import learning_router

    return create_fastapi_app(title="Verification API", routers=[learning_router])


async def process_golden_diff_for_task_impl(task_id: str) -> dict:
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
        cookie = await renew_cookie_impl(url)

    return await run_golden_diff_for_task(
        task_id, url, cookie, os.getenv("VERCEL_BYPASS_HEADER")
    )


def get_modal_url():
    """Get the Modal URL for the current function call.

    Uses Modal environment variables to dynamically construct the URL.
    The URL format is: https://modal.com/apps/{workspace}/{environment}/{app_id}
    """
    # https://modal.com/docs/guide/environment_variables#function-runtime-environment-variables
    environment = os.getenv("MODAL_ENVIRONMENT", "longdev")
    workspace = "shortcut"
    app_id = None

    # Try to get the actual app ID by looking up the deployed app
    # https://modal.com/docs/reference/modal.App#lookup
    try:
        deployed_app = modal.App.lookup(
            SHORTCUT_RUNNER_APP_NAME, environment_name=environment
        )
        app_id = deployed_app.app_id
        logger.info(f"Successfully looked up app_id: {app_id}")
    except Exception as e:
        logger.warning(f"Could not lookup app by name: {e}")

    logger.info(f"current_function_call_id: {current_function_call_id()}")
    logger.info(f"app_id: {app_id}")

    if app_id:
        # Use the app ID in the URL (persistent even if app is deleted)
        return (
            f"https://modal.com/apps/{workspace}/{environment}/{app_id}"
            f"?fcId={current_function_call_id()}&activeTab=logs"
        )
    else:
        # Fallback to app name if app ID is not available
        logger.debug("Using app name fallback URL")
        return (
            f"https://modal.com/apps/{workspace}/{environment}/deployed/{SHORTCUT_RUNNER_APP_NAME}"
            f"?fcId={current_function_call_id()}&activeTab=logs"
        )


async def run_shortcut_impl(
    task_definition: TaskDefinition,
    url: str | None = None,
    cookie_file: str | None = None,
    report_task_function: str | None = "report_task",
    existing_run_id: str | None = None,
):
    # Set defaults
    if cookie_file is None:
        cookie_file = COOKIE_FILE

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
        cookie = await renew_cookie_impl(url)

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
    task_data = task_definition.model_dump(mode="json")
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
                output_file=(
                    f"{TASK_DIR}/outputs/result.xlsx"
                    if os.path.exists(f"{TASK_DIR}/outputs")
                    else None
                ),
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
                "clientId": f"{task_definition.request_id}:{task_definition.task_id}",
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

    # Create BenchmarkExecution model
    # Collect all output files created during execution
    if not result.output_file:
        raise ValueError(
            f"🔵 No agent output file found for task {task_definition.task_id}"
        )
    print(f"🔵 Agent output file: {result.output_file}")

    # Write execution and verifications to Ocean
    print("🔵 Writing execution and verifications to Ocean...")
    # Calculate duration from actual timing or use result's reported duration
    if hasattr(result, "total_time_ms") and result.total_time_ms:
        duration_ms = result.total_time_ms
    elif execution_start_time and execution_end_time:
        # Calculate from our captured times
        duration_ms = (execution_end_time - execution_start_time).total_seconds() * 1000
    else:
        duration_ms = None

    # Convert timestamps to ISO format strings for storage
    if execution_start_time:
        execution_start_time = execution_start_time.isoformat()
    if execution_end_time:
        execution_end_time = execution_end_time.isoformat()

    # Build execution metadata
    execution_metadata = {
        "modal_url": get_modal_url(),
        "task_description": task_definition.task_description,
        "trial_number": task_definition.trial_number,
    }
    if hasattr(result, "share_link") and result.share_link:
        execution_metadata["share_link"] = result.share_link

    # Build execution context (should always be defined, not conditional)
    execution_context = {
        "url": url,
        "tags": task_definition.tags if task_definition.tags else [],
        "agent_commit_id": (
            task_definition.agent_commit_id if task_definition.agent_commit_id else None
        ),
    }

    ocean_execution_id = None
    try:
        with Ocean() as ocean:
            # Add agent trace and model to execution metadata
            agent_trace = AgentTrace(
                agent_name="shortcut",
                model=task_definition.model,
                message_history=result.conversation_parts,
            )

            # Create BenchmarkExecution model for the ocean write
            execution = BenchmarkExecution(
                agent_trace=agent_trace,
                benchmark_run_id=task_definition.request_id,
                task_id=task_definition.original_task_id,
                output_files=[result.output_file],
                code_execution_environment="spreadjs",
                started_at=execution_start_time,
                ended_at=execution_end_time,
                duration_ms=duration_ms,
                metadata=execution_metadata,
                execution_context=execution_context,
            )

            # Write to Ocean
            created = ocean.executions.create(execution)
            ocean_execution_id = created.id
            print(
                f"🔵 Successfully wrote to Ocean: execution ID {ocean_execution_id}, no verifications yet"
            )

    except Exception as e:
        print(f"⚠️ Failed to write to Ocean: {e}")
        # Don't fail the entire run if Ocean write fails
        logging.error(f"Ocean write failed: {traceback.format_exc()}", exc_info=True)

    # Stage 2: Check if we need to run validation
    golden_results = []  # Initialize outside the if block for later use
    if task_definition.golden_file:
        task_def = None
        with Ocean() as ocean:
            task_def = ocean.tasks.get(task_id=task_definition.original_task_id)
            if not task_def:
                logging.error(f"Task not found: {task_definition.original_task_id}")

        golden_handles = []
        if task_definition.programmatic_only:
            print("🔵 Running programmatic validation only (programmatic_only mode)...")
            # For programmatic_only, run unified verification once to get programmatic score

            golden_handles = [
                modal.Function.from_name(
                    SHORTCUT_RUNNER_APP_NAME, "run_verification"
                ).spawn(
                    task_definition=task_def,
                    agent_output_files=[result.output_file],
                    execution_id=ocean_execution_id,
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
                task_def = None
                with Ocean() as ocean:
                    task_def = ocean.tasks.get(task_id=task_definition.original_task_id)
                    if not task_def:
                        logging.error(
                            f"Task not found: {task_definition.original_task_id}"
                        )

                # Use spawn for non-blocking parallel execution
                handle = modal.Function.from_name(
                    SHORTCUT_RUNNER_APP_NAME, "run_verification"
                ).spawn(
                    task_definition=task_def,
                    agent_output_files=[result.output_file],
                    execution_id=ocean_execution_id,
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
        # Extract all non-None scores (includes -1 for errors)
        all_scores = [
            r.get("score") for r in golden_results if r.get("score") is not None
        ]

        # Use centralized average computation (excludes -1 error scores)
        verification_metadata = {
            "programmatic_scores": [{"score": s} for s in all_scores]
        }
        average_score = compute_average_programmatic_score(verification_metadata) or 0

        verification_summary = {
            "num_verification_runs": task_definition.num_verification_runs,
            "results": golden_results,
            "scores": all_scores,
            "average_score": average_score,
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


async def run_longcut_impl(
    run_definition: LongcutRunDefinition,
    cookie_file: str | None = None,
):
    # Set defaults
    if cookie_file is None:
        cookie_file = COOKIE_FILE

    run_info = run_definition.model_dump(mode="json")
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

            run_info = {}
            try:
                with open(f"{outdir}/run.json", "r") as f:
                    run_info = json.load(f)
            except Exception as e:
                print(f"Error loading run info: {e}")

            # Save failed longcut run to Ocean
            with Ocean() as ocean:
                benchmark_execution = BenchmarkExecution(
                    benchmark_run_id=run_definition.benchmark_id,
                    task_id=run_definition.task_id,
                    code_execution_environment="excel",
                    started_at=str(run_definition.timestamp.isoformat()),
                    ended_at=str(datetime.now(timezone.utc).isoformat()),
                    metadata={
                        "trial_number": run_definition.run_index,
                        "run_id": run_definition.run_id,
                    },
                    execution_context={
                        **run_info,
                        "status": "FAILED",
                        "error": str(e),
                        "api_url": run_definition.api_url,
                    },
                )
                created_execution = ocean.executions.create(
                    execution=benchmark_execution
                )
            print(f"Saved to ocean: {created_execution.id}")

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

    # Write execution to Ocean (save regardless of golden file)
    print("🔵 Writing execution to Ocean...")
    ocean_execution_id = None
    try:
        with Ocean() as ocean:
            # Create BenchmarkExecution model for the ocean write
            execution = BenchmarkExecution(
                benchmark_run_id=run_definition.benchmark_id,
                task_id=run_definition.task_id,
                code_execution_environment="excel",
                started_at=run_definition.timestamp.isoformat(),
                ended_at=datetime.now(timezone.utc).isoformat(),
                metadata={
                    "trial_number": run_definition.run_index,
                    "run_id": run_definition.run_id,
                },
                execution_context={
                    **run_info,
                    "api_url": run_definition.api_url,
                },
            )

            # Write to Ocean
            created = ocean.executions.create(execution)
            ocean_execution_id = created.id
            print(
                f"🔵 Successfully wrote to Ocean: execution ID {ocean_execution_id}, no verifications yet"
            )

    except Exception as e:
        print(f"⚠️ Failed to write to Ocean: {e}")
        logging.error(f"Ocean write failed: {traceback.format_exc()}", exc_info=True)

    # step 4: wrap up the test and check for golden validation; output is at
    #         located at gs://shortcut_bg_task/benchmark_runs/{BENCHMARK_ID}/{TASK_ID}/{RUN_ID}/output.xlsx
    if not run_definition.golden_file:
        return {"status": "success", "output_file": f"{outdir}/output.xlsx"}

    logging.info(
        f"Spawning {run_definition.num_verification_runs} verification agents for run {run_definition.run_id}"
    )

    verification_results = []

    # Get task definition for verification
    task_def = None
    with Ocean() as ocean:
        task_def = ocean.tasks.get(task_id=run_definition.task_id)

    for v in range(run_definition.num_verification_runs):
        verification_results.append(
            modal.Function.from_name(
                SHORTCUT_RUNNER_APP_NAME, "run_verification"
            ).spawn(
                agent_output_files=[f"{outdir}/output.xlsx"],
                task_definition=task_def,
                execution_id=ocean_execution_id,
            )
        )

    # step 5: return
    return {"status": "success", "output_file": f"{outdir}/output.xlsx"}


async def renew_cookie_impl(url: str, record_video: bool = False):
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


async def summarize_programmatic_score_impl(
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
        cookie = await renew_cookie_impl(url)

    result = await run_programmatic_diff_summary(
        output_file,
        golden_file,
        task_definition,
        url,
        cookie,
        os.getenv("VERCEL_BYPASS_HEADER"),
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
