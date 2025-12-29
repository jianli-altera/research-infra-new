#!/usr/bin/env python3
"""Modal image builders for webenv service (SpreadJS and Excel Online)"""

from pathlib import Path

import modal

import webenv
from webenv._paths import PYPROJECT_PATH
from webenv.server.excel.constants import VOLUME_MOUNT_PATH

# =============================================================================
# SpreadJS Modal Resources
# =============================================================================

app = modal.App.lookup("spreadsheet-webenv", create_if_missing=True)

# Headless SpreadJS server app and image
headless_app = modal.App.lookup("headless-spreadjs-server", create_if_missing=True)

# Volume for sharing session data and videos
webenv_volume = modal.Volume.from_name("spreadjs_webenv_volume", create_if_missing=True)
vercel_secret = modal.Secret.from_name(
    "vercel-secrets", environment_name="main", required_keys=["VERCEL_BYPASS_HEADER"]
)
better_auth_secret = modal.Secret.from_name(
    "better-auth-secrets",
    environment_name="main",
    required_keys=["BETTER_AUTH_EMAIL", "BETTER_AUTH_PASSWORD", "BETTER_AUTH_TOKEN"],
)

# JWT secret for generating OAuth2 access tokens directly (new auth flow)
# This avoids hitting any auth endpoints and bypasses rate limiting
jwt_auth_secret = modal.Secret.from_name(
    "benchmark-api-key",
    environment_name="main",
    required_keys=["JWT_SECRET_AUTH_SERVICE"],
)

# =============================================================================
# Excel Online Modal Resources
# =============================================================================

excel_sandbox_app = modal.App.lookup("excel-webenv", create_if_missing=True)

# Volume for sharing session data and videos (Excel)
excel_webenv_volume = modal.Volume.from_name(
    "excel_webenv_volume", create_if_missing=True
)

# Secrets for Microsoft auth (Excel Online)
microsoft_auth_secret = modal.Secret.from_name(
    "microsoft-auth-secrets",
    environment_name="dev",
    required_keys=[
        "AZURE_CLIENT_ID",
        "AZURE_CLIENT_SECRET",
        "AZURE_TENANT_ID",
        "AZURE_USER_ID",
        "SERVICE_ACCOUNT_EMAIL",
        "SERVICE_ACCOUNT_PASSWORD",
    ],
)

# Secret for Vercel protection bypass (Excel)
excel_vercel_secret = modal.Secret.from_name(
    "vercel-secret",
    environment_name="dev",
    required_keys=[
        "VERCEL_BYPASS_TOKEN",
        "SHORTCUT_VERCEL_BYPASS_TOKEN",
    ],
)


def build_sandbox_image(
    additional_env_vars: dict | None = None,
    pyproject_path: Path | str = PYPROJECT_PATH,
) -> modal.Image:
    """
    Build the sandbox image with browser automation and lightweight agent routes.

    This image includes:
    - Playwright and Chromium browser
    - FastAPI service for managing browser sessions
    - Lightweight in-memory agent routes (no Modal Dict/Queue dependencies)
    - All necessary system dependencies for headless browser operation
    """
    image = (
        modal.Image.debian_slim(python_version="3.12")
        .pip_install_from_pyproject(pyproject_path)
        .env(
            {
                "PYTHONUNBUFFERED": "1",
                "PLAYWRIGHT_BROWSERS_PATH": "/ms-playwright",
            }
        )
        .run_commands(
            # Install Playwright browsers
            "python -m playwright install chromium",
            "python -m playwright install-deps chromium",
        )
    )

    if additional_env_vars:
        image = image.env(additional_env_vars)

    # Add webenv source
    image = image.add_local_python_source(webenv.__name__, ignore=["*.md"])

    return image


def build_headless_image() -> modal.Image:
    """
    Get the pre-built headless SpreadJS server image.

    This image is built by GitHub Actions from shortcut/stash/proof-of-concept/Dockerfile
    and published to ghcr.io/lyfegame/shortcut/headless-server:latest.

    The headless server runs a Node.js server without browser automation,
    making it lighter weight than the full browser-based sandbox.
    """
    return modal.Image.from_registry(
        "ghcr.io/lyfegame/shortcut/headless-server:0.5.4",
    )


# =============================================================================
# Excel Auth Function
# =============================================================================

# App for running the Microsoft auth function (separate from sandbox)
excel_auth_app = modal.App("excel-auth")

# Image for the auth function (same as sandbox but standalone)
excel_auth_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install_from_pyproject(PYPROJECT_PATH)
    .env(
        {
            "PYTHONUNBUFFERED": "1",
            "PLAYWRIGHT_BROWSERS_PATH": "/ms-playwright",
        }
    )
    .run_commands(
        "python -m playwright install chromium",
        "python -m playwright install-deps chromium",
    )
    .add_local_python_source(webenv.__name__, ignore=["*.md"])
)


@excel_auth_app.function(
    image=excel_auth_image,
    volumes={VOLUME_MOUNT_PATH: excel_webenv_volume},
    secrets=[microsoft_auth_secret, excel_vercel_secret, better_auth_secret],
    timeout=600,  # 10 minutes for auth flow
    schedule=modal.Period(days=1),
)
async def run_microsoft_auth(
    source_url: str = "https://staging.plugin.shortcut.ai",
) -> dict:
    """
    Run Microsoft authentication and save auth state to volume.

    This is a Modal Function (not sandbox), so volume changes are automatically
    committed when the function completes.

    Args:
        source_url: The add-in source URL (e.g., "https://staging.tryshortcut.ai")

    Returns:
        dict with success status and any error message
    """
    import logging

    from playwright.async_api import async_playwright

    from webenv.server.excel.auth_utils import setup_base_auth_state_headless

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

    logger.info(f"Starting Microsoft auth flow for source_url: {source_url}")

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                await setup_base_auth_state_headless(browser, source_url)
                logger.info("Microsoft auth completed successfully")
                return {"success": True}
            finally:
                await browser.close()
    except Exception as e:
        logger.error(f"Microsoft auth failed: {e}")
        return {"success": False, "error": str(e)}


@excel_auth_app.local_entrypoint()
def test_microsoft_auth(source_url: str = "https://staging.plugin.shortcut.ai"):
    """
    Test entrypoint for Microsoft auth function.

    One-time usage:
        IMPORTANT: MUST RUN IN DEV ENV
        modal run --env dev shortcut_webenv/webenv/server/modal_utils.py --source-url "https://staging.plugin.shortcut.ai"
    or deploy cron job:
        modal deploy --env dev shortcut_webenv/webenv/server/modal_utils.py::excel_auth_app
    """
    print(f"Running Microsoft auth for: {source_url}")
    result = run_microsoft_auth.remote(source_url)
    print(f"Result: {result}")
    return result


def build_excel_sandbox_image(
    additional_env_vars: dict | None = None,
    pyproject_path: Path | str | None = None,
) -> modal.Image:
    """
    Build the sandbox image for Excel Online browser automation.

    This image includes:
    - Playwright and Chromium browser
    - FastAPI service for managing browser sessions
    - Microsoft authentication support for Excel Online
    - All necessary system dependencies for headless browser operation

    The base auth state (Microsoft login + manifest) is stored in the Modal volume
    at /data/excel_base_auth/ and loaded at session start time. Each session then
    performs Phase 2 authentication (add-in JWT) with a fresh token.

    Args:
        additional_env_vars: Extra environment variables to set
        pyproject_path: Path to pyproject.toml for dependencies (default: PYPROJECT_PATH)
    """
    if pyproject_path is None:
        pyproject_path = PYPROJECT_PATH

    # Verify paths exist
    pyproject_path = Path(pyproject_path).resolve()
    if not pyproject_path.exists():
        raise FileNotFoundError(f"pyproject.toml not found at: {pyproject_path}")

    image = (
        modal.Image.debian_slim(python_version="3.12")
        .pip_install_from_pyproject(pyproject_path)
        .env(
            {
                "PYTHONUNBUFFERED": "1",
                "PLAYWRIGHT_BROWSERS_PATH": "/ms-playwright",
            }
        )
        .run_commands(
            # Install Playwright browsers
            "python -m playwright install chromium",
            "python -m playwright install-deps chromium",
        )
    )

    if additional_env_vars:
        image = image.env(additional_env_vars)

    # Add webenv source (includes excel submodule)
    image = image.add_local_python_source(webenv.__name__, ignore=["*.md"])

    return image
