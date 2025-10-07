import asyncio
import json
import logging
import os
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import boto3
import modal
from service.constants import (
    MAX_CONCURRENT_QUERIES,
    SHORTCUT_RUNNER_APP_NAME,
)
from service.database import BenchmarkDatabase, safe_track_benchmark
from service.utils import get_git_commit_id
from deployment.image import image, image_with_playwright
from deployment.secret import (
    anthropic_secret,
    better_auth_secret,
    gcs_secret,
    shortcut_secret,
    vercel_secret,
)
from deployment.volume import gcp_test_bucket
from modal import current_function_call_id
from type.event import LongcutRunDefinition, ScoreDataPoint, TaskDefinition

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

app = modal.App(name=SHORTCUT_RUNNER_APP_NAME)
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


@app.function(
    image=image,
    volumes={"/data": gcp_test_bucket},
    secrets=[gcs_secret],  # For PostgreSQL access
    min_containers=1,
    proxy=proxy,
    timeout=1800,  # 30 minutes timeout to handle large golden diff generation
)
@modal.asgi_app()
def benchmark_api():
    """
    Minimal FastAPI app for listing benchmark runs in /data/task/benchmark*
    """

    from service.routes.benchmark_routes import benchmark_router
    from service.routes.helper_routes import helper_router
    from service.routes.learning_routes import learning_router
    from service.routes.test_handler_routes import test_handler_router
    from service.routes.visualization_routes import visualization_router
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    web_app = FastAPI(title="Benchmark API")

    web_app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "https://tryshortcut.ai",
            "https://staging.tryshortcut.ai",
            "https://www.tryshortcut.ai",
            "https://dev.tryshortcut.ai",
        ],
        allow_origin_regex="https://shortcut-full.*\\.vercel\\.app$",  # Only allows shortcut-full Vercel previews
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    web_app.include_router(benchmark_router)
    web_app.include_router(helper_router)
    web_app.include_router(learning_router)
    web_app.include_router(test_handler_router)
    web_app.include_router(visualization_router)

    credentials_json = os.environ.get("GCP_CREDENTIALS_JSON", "")

    if credentials_json:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write(credentials_json)
            credentials_path = f.name

        # Set the environment variable for the SDK
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = credentials_path
    else:
        raise Exception("no google credentials json found")

    return web_app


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
    from service.agents.golden_diff_agent import run_golden_diff_for_task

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
    max_containers=100,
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
    from service.runners.playwright_runner import ShortcutRunner

    # Variable to store the actual commit ID being used
    agent_commit_id = None

    # Checkout the specified git commit if provided
    if task_definition.agent_commit_id:
        print(f"🔵 CHECKING OUT COMMIT: {task_definition.agent_commit_id}")
        try:
            import subprocess

            # Check if we're in a git repository
            git_check = subprocess.run(
                ["git", "rev-parse", "--git-dir"], capture_output=True, text=True
            )

            if git_check.returncode != 0:
                print("⚠️  Not in a git repository. Running with current code version.")
                agent_commit_id = "unknown"
            else:
                # Get current commit for logging
                try:
                    current_commit_result = subprocess.run(
                        ["git", "rev-parse", "HEAD"],
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                    current_commit = current_commit_result.stdout.strip()[:8]
                    print(f"   Current commit: {current_commit}")
                except subprocess.CalledProcessError:
                    print("   Could not determine current commit")
                    current_commit = "unknown"

                # First, fetch the latest commits
                subprocess.run(
                    ["git", "fetch", "origin"], check=True, capture_output=True
                )

                # Then checkout the specific commit
                result = subprocess.run(
                    ["git", "checkout", task_definition.agent_commit_id],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                print(
                    f"✅ Successfully checked out commit: {task_definition.agent_commit_id}"
                )

                # Get the actual commit ID after checkout
                agent_commit_id = subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    capture_output=True,
                    check=True,
                    text=True,
                ).stdout.strip()
                print(f"   Now at commit: {agent_commit_id[:8]}")

        except subprocess.CalledProcessError as e:
            print(
                f"❌ Failed to checkout commit {task_definition.agent_commit_id}: {e}"
            )
            print(f"   stdout: {e.stdout}")
            print(f"   stderr: {e.stderr}")
            # Continue anyway - the agent will run with whatever code is available
            agent_commit_id = get_git_commit_id() or "unknown"
        except Exception as e:
            print(f"❌ Unexpected error during git checkout: {e}")
            # Continue anyway
            agent_commit_id = get_git_commit_id() or "unknown"
    else:
        print("🔵 No agent_commit_id specified, using current code")
        # Use the existing get_git_commit_id function
        agent_commit_id = get_git_commit_id() or "unknown"
        if agent_commit_id != "unknown":
            print(f"   Current commit: {agent_commit_id[:8]} (full: {agent_commit_id})")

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
    task_data["agent_commit_id"] = agent_commit_id

    with open(
        f"{REQUEST_BASE_DIR}/task_{task_definition.task_id}.json",
        "w",
    ) as f:
        json.dump(task_data, f, indent=2)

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
                from type.event import ShortcutRunnerResult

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
            from type.event import ShortcutRunnerResult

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

        # Run the query
        result = await runner.run(
            user_query=task_definition.task_description,
            input_file=str(input_file),
            supplementary_file_paths=supplementary_file_paths,
            output_dir=f"{TASK_DIR}/outputs",
            task_name="simple_run",
            timeout_ms=2700000,  # 45 minutes
        )

        with open(
            f"{REQUEST_BASE_DIR}/task_{task_definition.task_id}_result.json",
            "w",
        ) as f:
            json.dump(result.model_dump(), f, indent=2)

        # Track benchmark progress
        db = BenchmarkDatabase()
        safe_track_benchmark(
            db, "stage1", task_definition.request_id, success=result.success
        )

    # Stage 2: Check if we need to run validation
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
                )
                golden_handles.append(handle)

        # Wait for all validations to complete and get their results
        golden_results = []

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
    run_info["agent_commit_id"] = get_git_commit_id() or "unknown"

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
                    safe_track_benchmark(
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
    safe_track_benchmark(db, "stage1", run_definition.benchmark_id, success=True)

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
):
    """
    Unified verification function for both shortcut and longcut runs.
    Combines logic from run_golden_validation and longcut_verification.
    """
    import re
    from datetime import datetime, timezone

    from runners.playwright_runner import ShortcutRunner
    from type.event import ShortcutRunnerResult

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
            from type.event import TaskDefinition as TD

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

            db.save_score(score_data=score_data)
            print(
                f"🔵 SAVED SCORE TO DATABASE, task: {original_task_id}, score: {score_data.score}"
            )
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
        safe_track_benchmark(db, "verification", benchmark_run_id)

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
    from runners.fetch_cookie import get_better_auth_cookie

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
    from programmatic_verification.tests.verify_benchmark_run import get_task_metadata
    from programmatic_verification.verifier_definitions.verifier_accuracy import (
        verify as verify_accuracy,
    )
    from programmatic_verification.verifier_definitions.verifier_spreadsheetbench import (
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
            score = score * 10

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
            score = score * 10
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
        db.save_programmatic_score(
            score_data=ScoreDataPoint(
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
            ),
            verification_type=verification_type,  # Use the actual verification type from run_task_verifier
        )
        logging.info(
            f"Saved programmatic verification score {score:.2f} for task {task_definition.original_task_id} (type: {verification_type})"
        )

        # Track programmatic completion
        safe_track_benchmark(db, "programmatic", task_definition.request_id)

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
    from service.agents.programmatic_diff_agent import (
        run_programmatic_diff_summary,
    )

    url = os.environ.get("SHORTCUT_URL", "https://dev.tryshortcut.ai")
    cookie = get_cookie(COOKIE_FILE, url)
    if not cookie:
        cookie = await renew_cookie.local(url)

    return await run_programmatic_diff_summary(
        output_file,
        golden_file,
        task_definition,
        url,
        cookie,
        os.getenv("VERCEL_BYPASS_HEADER"),
    )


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
