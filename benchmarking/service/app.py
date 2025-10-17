import modal

from benchmarking.deployment.image import image, image_with_playwright
from benchmarking.deployment.secret import (
    anthropic_secret,
    better_auth_secret,
    gcs_secret,
    langsmith_secret,
    shortcut_secret,
    vercel_secret,
)
from benchmarking.deployment.volume import gcp_test_bucket
from benchmarking.service.constants import (
    SHORTCUT_RUNNER_APP_NAME,
    VERIFICATION_APP_NAME,
)

app = modal.App(name=SHORTCUT_RUNNER_APP_NAME)
# Create a separate app for verification endpoints
verification_app = modal.App(name=VERIFICATION_APP_NAME)
proxy = modal.Proxy.from_name("shortcut-benchmark", environment_name="staging")


# Database Service Modal Function Definition
@app.cls(
    image=image,
    secrets=[gcs_secret],
    min_containers=2,
    max_containers=5,
    scaledown_window=1800,
    timeout=300,
)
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
    secrets=[gcs_secret],
    env={"SHORTCUT_RUNNER_APP_NAME": SHORTCUT_RUNNER_APP_NAME},
)
def initialize_playwright_queue():
    """Initialize the playwright queue. Implementation in main.py"""
    from benchmarking.service import main

    return main.initialize_playwright_queue_impl()


# Benchmark API
@app.function(
    image=image,
    volumes={"/data": gcp_test_bucket},
    secrets=[gcs_secret],
    env={"SHORTCUT_RUNNER_APP_NAME": SHORTCUT_RUNNER_APP_NAME},
    min_containers=10,
    max_containers=20,
    scaledown_window=600,
    proxy=proxy,
    timeout=1800,
)
@modal.concurrent(max_inputs=100, target_inputs=30)
@modal.asgi_app()
def benchmark_api():
    """Main FastAPI app for benchmark operations. Implementation in main.py"""
    from benchmarking.service import main

    return main.create_benchmark_api()


# Verification API
@verification_app.function(
    image=image,
    volumes={"/data": gcp_test_bucket},
    secrets=[gcs_secret],
    env={"SHORTCUT_RUNNER_APP_NAME": SHORTCUT_RUNNER_APP_NAME},
    min_containers=5,
    max_containers=50,
    scaledown_window=300,
    proxy=proxy,
    timeout=1800,
)
@modal.concurrent(max_inputs=100, target_inputs=30)
@modal.asgi_app()
def verification_api():
    """Dedicated FastAPI app for verification endpoints. Implementation in main.py"""
    from benchmarking.service import main

    return main.create_verification_api()


# Process Golden Diff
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
async def process_golden_diff_for_task(task_id: str) -> dict:
    """Process golden diff for a task. Implementation in main.py"""
    from benchmarking.service import main

    return await main.process_golden_diff_for_task_impl(task_id)


# Run Shortcut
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
    env={"SHORTCUT_RUNNER_APP_NAME": SHORTCUT_RUNNER_APP_NAME},
    timeout=6000,
    min_containers=1,
    max_containers=700,
    proxy=proxy,
)
async def run_shortcut(
    task_definition,
    url: str | None = None,
    cookie_file: str | None = None,
    report_task_function: str | None = "report_task",
    existing_run_id: str | None = None,
):
    """Run shortcut benchmark task. Implementation in main.py"""
    from benchmarking.service import main

    return await main.run_shortcut_impl(
        task_definition, url, cookie_file, report_task_function, existing_run_id
    )


# Run Longcut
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
    timeout=6000,
    min_containers=1,
    max_containers=200,
    proxy=proxy,
)
async def run_longcut(
    run_definition,
    cookie_file: str | None = None,
    report_task_function: str | None = "report_task",
):
    """Run longcut benchmark task. Implementation in main.py"""
    from benchmarking.service import main

    return await main.run_longcut_impl(
        run_definition, cookie_file, report_task_function
    )


# Run Unified Verification
@app.function(
    image=image_with_playwright,
    secrets=[
        anthropic_secret,
        vercel_secret,
        better_auth_secret,
        shortcut_secret,
        gcs_secret,
        langsmith_secret,
    ],
    volumes={"/data": gcp_test_bucket},
    env={"SHORTCUT_RUNNER_APP_NAME": SHORTCUT_RUNNER_APP_NAME},
    timeout=3900,
    min_containers=1,
    max_containers=100,
    proxy=proxy,
)
async def run_unified_verification(
    stage1_output: str | None,
    url: str | None = None,
    cookie_file: str | None = None,
    report_task_function: str | None = "report_task",
    verifier_run_number: int = 0,
    task_definition=None,
    run_definition=None,
    stage1_dir: str | None = None,
    stage1_runid: str | None = None,
    verifier_id: str = "",
    ocean_execution_id: str | None = None,
):
    """Run unified verification. Implementation in main.py"""
    from benchmarking.service import main

    return await main.run_unified_verification_impl(
        stage1_output,
        url,
        cookie_file,
        report_task_function,
        verifier_run_number,
        task_definition,
        run_definition,
        stage1_dir,
        stage1_runid,
        verifier_id,
        ocean_execution_id,
    )


# Renew Cookie
@app.function(
    image=image_with_playwright,
    secrets=[vercel_secret, better_auth_secret, shortcut_secret],
    volumes={"/data": gcp_test_bucket},
)
async def renew_cookie(url: str, record_video: bool = False):
    """Renew cookie for shortcut URL. Implementation in main.py"""
    from benchmarking.service import main

    return await main.renew_cookie_impl(url, record_video)


# Run Programmatic Verification
@app.function(
    image=image,
    secrets=[
        anthropic_secret,
        gcs_secret,
        langsmith_secret,
    ],
    volumes={"/data": gcp_test_bucket},
    env={"SHORTCUT_RUNNER_APP_NAME": SHORTCUT_RUNNER_APP_NAME},
    timeout=1800,
    proxy=proxy,
)
async def run_programmatic_verification(
    task_definition,
    output_file: str,
    input_file: str | None = None,
    url: str | None = None,
    is_longcut: bool = False,
    ocean_execution_id: str | None = None,
):
    """Run programmatic verification. Implementation in main.py"""
    from benchmarking.service import main

    return await main.run_programmatic_verification_impl(
        task_definition, output_file, input_file, url, is_longcut, ocean_execution_id
    )


# Summarize Programmatic Score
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
    output_file: str, golden_file: str, task_definition
) -> tuple[str, str]:
    """Summarize programmatic score differences. Implementation in main.py"""
    from benchmarking.service import main

    return await main.summarize_programmatic_score_impl(
        output_file, golden_file, task_definition
    )
