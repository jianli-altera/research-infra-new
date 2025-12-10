#!/usr/bin/env python3
"""Modal image builders for webenv service (SpreadJS and Excel Online)"""

from pathlib import Path

import modal

import webenv
from webenv._paths import AUTH_EXCEL_DIR, PYPROJECT_PATH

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
    ],
)

# Secret for Vercel protection bypass (Excel)
excel_vercel_secret = modal.Secret.from_name(
    "vercel-secret",
    environment_name="dev",
    required_keys=[
        "VERCEL_BYPASS_TOKEN",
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


def build_excel_sandbox_image(
    additional_env_vars: dict | None = None,
    pyproject_path: Path | str | None = None,
    auth_dir: Path | str | None = None,
) -> modal.Image:
    """
    Build the sandbox image for Excel Online browser automation.

    This image includes:
    - Playwright and Chromium browser
    - FastAPI service for managing browser sessions
    - Microsoft authentication support for Excel Online
    - All necessary system dependencies for headless browser operation

    Args:
        additional_env_vars: Extra environment variables to set
        pyproject_path: Path to pyproject.toml for dependencies (default: PYPROJECT_PATH)
        auth_dir: Path to .auth-excel directory with Microsoft auth state files (default: AUTH_EXCEL_DIR)
    """
    # Use centralized paths from _paths.py, with fallback to /root/.auth-excel in Modal containers
    if pyproject_path is None:
        pyproject_path = PYPROJECT_PATH

    if auth_dir is None:
        # Check Modal container path first, then fall back to standard AUTH_EXCEL_DIR
        modal_auth_dir = Path("/root/.auth-excel")
        if modal_auth_dir.exists():
            auth_dir = modal_auth_dir
        else:
            auth_dir = AUTH_EXCEL_DIR
    auth_dir = Path(auth_dir).resolve()

    # Verify paths exist
    pyproject_path = Path(pyproject_path).resolve()
    if not pyproject_path.exists():
        raise FileNotFoundError(f"pyproject.toml not found at: {pyproject_path}")

    if not auth_dir.exists():
        raise FileNotFoundError(
            f"Auth directory not found at: {auth_dir}\n"
            "Run 'python -m webenv.cli.excel.setup_addin_auth' to set up Microsoft auth."
        )

    auth_state_file = auth_dir / "microsoft_auth.json"
    if not auth_state_file.exists():
        raise FileNotFoundError(
            f"Microsoft auth state not found at: {auth_state_file}\n"
            "Run 'python -m webenv.cli.excel.setup_addin_auth' to set up Microsoft auth."
        )

    image = (
        modal.Image.debian_slim(python_version="3.12")
        .pip_install_from_pyproject(pyproject_path)
        .env(
            {
                "PYTHONUNBUFFERED": "1",
                "PLAYWRIGHT_BROWSERS_PATH": "/ms-playwright",
                "EXCEL_AUTH_DIR": "/root/.auth-excel",  # Tell the app where to find auth files
            }
        )
        .run_commands(
            # Install Playwright browsers
            "python -m playwright install chromium",
            "python -m playwright install-deps chromium",
        )
        # Add auth files to the image
        .add_local_dir(str(auth_dir), "/root/.auth-excel")
    )

    if additional_env_vars:
        image = image.env(additional_env_vars)

    # Add webenv source (includes excel submodule)
    image = image.add_local_python_source(webenv.__name__, ignore=["*.md"])

    return image
