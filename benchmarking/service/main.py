import logging
import os
import tempfile

import modal
from modal import current_function_call_id

from benchmarking.service.constants import get_shortcut_runner_app_name
from benchmarking.service.type.event import TaskDefinition

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger(__name__)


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
    from fastapi.openapi.utils import get_openapi

    web_app = FastAPI(title=title)

    # Custom OpenAPI schema to add security schemes for Swagger UI "Authorize" button
    def custom_openapi():
        if web_app.openapi_schema:
            return web_app.openapi_schema
        openapi_schema = get_openapi(
            title=title,
            version="1.0.0",
            routes=web_app.routes,
        )
        # Add security schemes
        openapi_schema["components"]["securitySchemes"] = {
            "ApiKeyAuth": {
                "type": "apiKey",
                "in": "header",
                "name": "Authorization",
                "description": "Enter: ApiKey YOUR_API_KEY (e.g., 'ApiKey abc123...')",
            },
            "BearerAuth": {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "JWT",
                "description": "Enter your JWT token (without 'Bearer ' prefix)",
            },
        }
        # Apply security globally to all endpoints
        openapi_schema["security"] = [
            {"ApiKeyAuth": []},
            {"BearerAuth": []},
        ]
        web_app.openapi_schema = openapi_schema
        return web_app.openapi_schema

    web_app.openapi = custom_openapi

    web_app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "https://tryshortcut.ai",
            "https://staging.tryshortcut.ai",
            "https://www.tryshortcut.ai",
            "https://dev.tryshortcut.ai",
            "https://benchmark.shortcut.ai",
        ],
        allow_origin_regex=(
            r"https?://localhost(:\d+)?$|"  # Matches http(s)://localhost with any port or no port
            r"https://[^.]+\.shortcut\.ai$|"  # Matches anything.shortcut.ai
            r"https://(?:[^.]+\.)+shortcut\.ai$|"  # Matches anything.anything.shortcut.ai (any subdomain level)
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


API_TITLE = "Benchmark API"


def create_benchmark_api():
    """
    Main FastAPI app for benchmark operations (excluding learning/verification endpoints).
    Uses FastAPI's lifespan context manager to initialize DB pool once per container.
    """
    from benchmarking.service.api.v1.router import v1_router
    from benchmarking.service.routes.helper_routes import helper_router
    from benchmarking.service.routes.test_handler_routes import test_handler_router
    from benchmarking.service.routes.visualization_routes import visualization_router

    return create_fastapi_app(
        title=API_TITLE,
        routers=[
            helper_router,
            test_handler_router,
            visualization_router,
            v1_router,  # v1 REST API (includes all /v1/* endpoints)
        ],
    )


def get_api_url():
    environment = os.getenv("MODAL_ENVIRONMENT", "longdev")
    return f"https://shortcut-{environment}--{get_shortcut_runner_app_name()}-{API_TITLE.lower().replace(' ', '-')}.modal.run"


def create_verification_api():
    """
    Dedicated FastAPI app for learning/verification endpoints (/verify, /verify-with-file).
    This is separated to allow independent scaling and deployment from the main benchmark API.
    """
    from benchmarking.service.routes.learning_routes import learning_router

    return create_fastapi_app(title="Verification API", routers=[learning_router])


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
            get_shortcut_runner_app_name(), environment_name=environment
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
            f"https://modal.com/apps/{workspace}/{environment}/deployed/{get_shortcut_runner_app_name()}"
            f"?fcId={current_function_call_id()}&activeTab=logs"
        )


async def summarize_programmatic_score_impl(
    output_file: str, golden_file: str, task_definition: TaskDefinition
) -> tuple[str, str]:
    """
    Summarize the differences between the output and golden file.

    TODO: This function previously used ShortcutRunner with Playwright to generate
    AI-powered diff summaries via the programmatic_diff_agent. The Playwright-based
    approach has been deprecated. Options for reimplementation:
    - Use a direct LLM call for file comparison
    - Integrate with an external diff service
    - Return basic file comparison metrics

    Args:
        output_file: The output file to summarize
        golden_file: The golden file to summarize
        task_definition: The task definition

    Returns:
        Tuple of (summary_text, share_link) - currently returns placeholder
    """
    # TODO: Implement new verification summarization strategy
    return (
        f"Verification summary pending implementation for task {task_definition.task_id}",
        "",
    )
