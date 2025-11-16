#!/usr/bin/env python3
"""Modal image builders for SpreadJS webenv service"""

from pathlib import Path

import modal

import multicut.webenv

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


def build_sandbox_image(
    additional_env_vars: dict | None = None,
    pyproject_path: str = Path(__file__).parent.parent / "pyproject.toml",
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
    image = image.add_local_python_source(multicut.webenv.__name__, ignore=["*.md"])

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
