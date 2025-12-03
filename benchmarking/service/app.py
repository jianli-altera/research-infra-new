from typing import Dict, Optional, Union

import modal
from fundamental_ocean.modal_utils.app_names import create_env_secret
from fundamental_ocean.models import Task, VerificationType

from benchmarking.deployment.image import image, image_with_playwright
from benchmarking.deployment.secret import (
    anthropic_secret,
    benchmark_auth_secret,
    better_auth_secret,
    executor_secret,
    gcs_secret,
    github_token_secret,
    langsmith_secret,
    shortcut_secret,
    vercel_secret,
)
from benchmarking.deployment.volume import gcp_test_bucket
from benchmarking.service.constants import (
    SHORTCUT_RUNNER_APP_NAME,
    VERIFICATION_APP_NAME,
)
from benchmarking.service.main import (
    renew_cookie_impl,
    run_longcut_impl,
    run_shortcut_impl,
    summarize_programmatic_score_impl,
)
from benchmarking.service.request_models import (
    StartBenchmarkRunByTagsRequest,
    StartBenchmarkRunByTaskIdsRequest,
)
from benchmarking.service.run_benchmark_task import (
    run_benchmark_task_impl,
)
from benchmarking.service.utils import get_session_api_url
from benchmarking.service.verifier import run_verification_impl

app = modal.App(name=SHORTCUT_RUNNER_APP_NAME)
# Create a separate app for verification endpoints
verification_app = modal.App(name=VERIFICATION_APP_NAME)
proxy = modal.Proxy.from_name("shortcut-benchmark", environment_name="staging")


# Database Service Modal Function Definition
@app.cls(
    image=image,
    secrets=create_env_secret(
        gcs_secret,
        SHORTCUT_RUNNER_APP_NAME=SHORTCUT_RUNNER_APP_NAME,
        VERIFICATION_APP_NAME=VERIFICATION_APP_NAME,
    ),
    min_containers=2,
    max_containers=5,
    scaledown_window=1800,
    timeout=300,
    proxy=proxy,
)
@modal.concurrent(max_inputs=20, target_inputs=10)
class DatabaseService:
    """
    Modal function wrapper for centralized database service.
    Implementation in database_service.py
    """

    @modal.enter()
    async def initialize_pool(self):
        """Initialize the connection pool at container startup"""
        from benchmarking.service.database_service import DatabaseServiceImpl

        self._impl = DatabaseServiceImpl()
        await self._impl.initialize_pool()

    @modal.exit()
    async def close_pool(self):
        """Close the connection pool at container shutdown"""
        if hasattr(self, "_impl"):
            await self._impl.close_pool()

    @modal.method()
    async def execute_operation(self, operation: str, params: dict) -> dict:
        """Execute a database operation"""
        if not hasattr(self, "_impl"):
            return {"success": False, "error": "Service not initialized"}
        return await self._impl.execute_operation(operation, params)


# Playwright Queue Initialization
@app.function(
    image=image,
    secrets=create_env_secret(
        gcs_secret,
        SHORTCUT_RUNNER_APP_NAME=SHORTCUT_RUNNER_APP_NAME,
        VERIFICATION_APP_NAME=VERIFICATION_APP_NAME,
    ),
    proxy=proxy,
)
def initialize_playwright_queue():
    """Initialize the playwright queue. Implementation in main.py"""
    from benchmarking.service import main

    return main.initialize_playwright_queue_impl()


# Benchmark API
@app.function(
    image=image,
    volumes={"/data": gcp_test_bucket},
    secrets=create_env_secret(
        gcs_secret,
        anthropic_secret,  # Required for Kraken analysis combining step
        langsmith_secret,  # Required for Kraken analysis tracing
        benchmark_auth_secret,  # Required for JWT and API key authentication
        github_token_secret,  # Required for fetching branches from lyfegame/longcut
        SHORTCUT_RUNNER_APP_NAME=SHORTCUT_RUNNER_APP_NAME,
        VERIFICATION_APP_NAME=VERIFICATION_APP_NAME,
    ),
    min_containers=10,
    max_containers=200,
    scaledown_window=600,
    proxy=proxy,
    timeout=1800,
)
@modal.concurrent(max_inputs=10, target_inputs=5)
@modal.asgi_app()
def benchmark_api():
    """Main FastAPI app for benchmark operations. Implementation in main.py"""
    from benchmarking.service import main

    return main.create_benchmark_api()


# Verification API
@verification_app.function(
    image=image,
    volumes={"/data": gcp_test_bucket},
    secrets=create_env_secret(
        gcs_secret,
        benchmark_auth_secret,  # Required for JWT and API key authentication
        SHORTCUT_RUNNER_APP_NAME=SHORTCUT_RUNNER_APP_NAME,
        VERIFICATION_APP_NAME=VERIFICATION_APP_NAME,
    ),
    min_containers=5,
    max_containers=200,
    scaledown_window=300,
    proxy=proxy,
    timeout=1800,
)
@modal.asgi_app()
def verification_api():
    """Dedicated FastAPI app for verification endpoints. Implementation in main.py"""
    from benchmarking.service import main

    return main.create_verification_api()


# Process Golden Diff
@app.function(
    image=image_with_playwright,
    volumes={"/data": gcp_test_bucket},
    secrets=create_env_secret(
        anthropic_secret,
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        gcs_secret,
        SHORTCUT_RUNNER_APP_NAME=SHORTCUT_RUNNER_APP_NAME,
        VERIFICATION_APP_NAME=VERIFICATION_APP_NAME,
    ),
    timeout=1800,
    min_containers=0,
    max_containers=100,
    proxy=proxy,
)
async def process_golden_diff_for_task(task_id: str) -> dict:
    """Process golden diff for a task. Implementation in main.py"""
    from benchmarking.service import main

    return await main.process_golden_diff_for_task_impl(task_id)


# Run Shortcut
@app.function(
    image=image_with_playwright,
    secrets=create_env_secret(
        anthropic_secret,
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        gcs_secret,
        SHORTCUT_RUNNER_APP_NAME=SHORTCUT_RUNNER_APP_NAME,
        VERIFICATION_APP_NAME=VERIFICATION_APP_NAME,
    ),
    volumes={"/data": gcp_test_bucket},
    timeout=6000,
    min_containers=1,
    max_containers=500,
    proxy=proxy,
)
async def run_shortcut(
    task_definition,
    url: str | None = None,
    cookie_file: str | None = None,
    report_task_function: str | None = "report_task",
    existing_run_id: str | None = None,
    benchmark_run_id: str | None = None,
):
    """Run shortcut benchmark task. Implementation in main.py"""

    return await run_shortcut_impl(
        task_definition,
        url,
        cookie_file,
        report_task_function,
        existing_run_id,
        benchmark_run_id,
    )


@app.function(
    image=image_with_playwright,
    secrets=create_env_secret(
        anthropic_secret,
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        gcs_secret,
        executor_secret,
        SHORTCUT_RUNNER_APP_NAME=SHORTCUT_RUNNER_APP_NAME,
        VERIFICATION_APP_NAME=VERIFICATION_APP_NAME,
        SESSION_API_URL=get_session_api_url(),
    ),
    volumes={"/data": gcp_test_bucket},
    timeout=36000,  # 10 hours for processing multiple tasks
    min_containers=1,
    max_containers=500,
    proxy=proxy,
)
async def run_shortcut_batch(
    task_definitions: list,
    url: str | None = None,
    cookie_file: str | None = None,
    report_task_function: str | None = "report_task",
    existing_run_id: str | None = None,
    benchmark_run_id: str | None = None,
):
    """
    Run multiple shortcut benchmark tasks sequentially in a single container.

    This function processes a batch of tasks one by one, avoiding the need for
    semaphore-based concurrency control and preventing idle containers.

    Args:
        task_definitions: List of TaskDefinition objects to process sequentially
        url: Target URL for the shortcut runner
        cookie_file: Path to cookie file
        report_task_function: Function name for reporting results
        existing_run_id: ID of existing run for reverification
        benchmark_run_id: ID of benchmark run for tracking

    Returns:
        Dict with results for all processed tasks
    """
    from benchmarking.service.main import run_shortcut_impl

    results = []
    print(
        f"🔵 Batch worker starting: processing {len(task_definitions)} tasks sequentially"
    )

    for i, task_def in enumerate(task_definitions):
        print(
            f"🔵 Batch worker: processing task {i + 1}/{len(task_definitions)} - {task_def.task_id}"
        )
        try:
            result = await run_shortcut_impl(
                task_def,
                url,
                cookie_file,
                report_task_function,
                existing_run_id,
                benchmark_run_id,
            )
            results.append(
                {"task_id": task_def.task_id, "status": "success", "result": result}
            )
            print(
                f"✅ Batch worker: completed task {i + 1}/{len(task_definitions)} - {task_def.task_id}"
            )
        except Exception as e:
            print(
                f"❌ Batch worker: failed task {i + 1}/{len(task_definitions)} - {task_def.task_id}: {e}"
            )
            results.append(
                {"task_id": task_def.task_id, "status": "failed", "error": str(e)}
            )

    print(f"🔵 Batch worker completed: {len(results)} tasks processed")
    return {
        "total_tasks": len(task_definitions),
        "completed": sum(1 for r in results if r["status"] == "success"),
        "failed": sum(1 for r in results if r["status"] == "failed"),
        "results": results,
    }


# Run Benchmark Task
@app.function(
    image=image_with_playwright,
    secrets=create_env_secret(
        anthropic_secret,
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        gcs_secret,
        executor_secret,
        SHORTCUT_RUNNER_APP_NAME=SHORTCUT_RUNNER_APP_NAME,
        VERIFICATION_APP_NAME=VERIFICATION_APP_NAME,
        SESSION_API_URL=get_session_api_url(),  # Computed at deployment time
    ),
    volumes={"/data": gcp_test_bucket},
    timeout=8000,  # > 120 mins (max custom timeout)
    min_containers=1,
    max_containers=500,
    proxy=proxy,
)
async def run_benchmark_task(
    benchmark_run_id: str,
    task: Task,
    verifier_frequencies: Dict[VerificationType, int],
    request: Union[StartBenchmarkRunByTagsRequest, StartBenchmarkRunByTaskIdsRequest],
    trial_number: int,
):
    """Start benchmark run. Implementation in main.py"""

    return await run_benchmark_task_impl(
        benchmark_run_id, task, verifier_frequencies, request, trial_number
    )


# Run Longcut
@app.function(
    image=image,
    secrets=create_env_secret(
        anthropic_secret,
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        gcs_secret,
        SHORTCUT_RUNNER_APP_NAME=SHORTCUT_RUNNER_APP_NAME,
        VERIFICATION_APP_NAME=VERIFICATION_APP_NAME,
    ),
    volumes={"/data": gcp_test_bucket},
    timeout=6000,
    min_containers=1,
    max_containers=200,
    proxy=proxy,
)
async def run_longcut(
    run_definition,
    cookie_file: str | None = None,
):
    """Run longcut benchmark task. Implementation in main.py"""

    return await run_longcut_impl(run_definition, cookie_file)


# Renew Cookie
@app.function(
    image=image_with_playwright,
    secrets=create_env_secret(
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        SHORTCUT_RUNNER_APP_NAME=SHORTCUT_RUNNER_APP_NAME,
        VERIFICATION_APP_NAME=VERIFICATION_APP_NAME,
    ),
    volumes={"/data": gcp_test_bucket},
    proxy=proxy,
)
async def renew_cookie(url: str, record_video: bool = False):
    """Renew cookie for shortcut URL. Implementation in main.py"""

    return await renew_cookie_impl(url, record_video)


@app.function(
    image=image,
    secrets=create_env_secret(
        anthropic_secret,
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        gcs_secret,
        langsmith_secret,
        executor_secret,
        SHORTCUT_RUNNER_APP_NAME=SHORTCUT_RUNNER_APP_NAME,
        VERIFICATION_APP_NAME=VERIFICATION_APP_NAME,
    ),
    volumes={"/data": gcp_test_bucket},
    timeout=3900,
    min_containers=1,
    max_containers=100,
    proxy=proxy,
)
async def run_verification(
    agent_output_files: list[str],
    task_definition: Task | None = None,
    verification_type: VerificationType | None = None,
    summarize: bool = False,
    execution_id: Optional[str] = None,
    trigger_analysis: bool = False,
    fetch_trace: bool = False,
) -> dict:
    """Run verification. Implementation in verifier.py"""

    result = await run_verification_impl(
        agent_output_files,
        task_definition,
        verification_type,
        summarize,
        execution_id,
        trigger_analysis,
        fetch_trace,
    )
    return result.model_dump(mode="json")  # Serialize enums to strings


# Summarize Programmatic Score
@app.function(
    image=image_with_playwright,
    volumes={"/data": gcp_test_bucket},
    secrets=create_env_secret(
        anthropic_secret,
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        gcs_secret,
        SHORTCUT_RUNNER_APP_NAME=SHORTCUT_RUNNER_APP_NAME,
        VERIFICATION_APP_NAME=VERIFICATION_APP_NAME,
    ),
    timeout=1800,
    min_containers=0,
    max_containers=100,
    proxy=proxy,
)
async def summarize_programmatic_score(
    output_file: str, golden_file: str, task_definition
) -> tuple[str, str]:
    """Summarize programmatic score differences. Implementation in main.py"""

    return await summarize_programmatic_score_impl(
        output_file, golden_file, task_definition
    )
