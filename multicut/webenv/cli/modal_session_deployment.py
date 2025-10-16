"""
Modal Deployment for Session Management API
Deploys the session management FastAPI app to Modal
"""

import logging
from pathlib import Path

import modal

import multicut.webenv.server

logging.basicConfig(level=logging.INFO)

# Create Modal app
app = modal.App("spreadsheet-session-api")

# Build image with dependencies
session_api_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install_from_pyproject(Path(__file__).parent.parent / "pyproject.toml")
    .env(
        {
            "PYTHONUNBUFFERED": "1",
        }
    )
    .add_local_python_source(
        multicut.webenv.__name__,
        ignore=[
            "*.md",
            "__pycache__/**",
            ".venv/**",
            "uv.lock",
            "cli/**",
            "examples/**",
        ],
    )
)


@app.function(
    image=session_api_image,
    timeout=3600,  # 1 hour timeout for long-running operations
    secrets=[modal.Secret.from_name("vercel-secrets", environment_name="main")],
)
@modal.asgi_app()
def session_api():
    """
    FastAPI app for managing spreadsheet sessions via Modal sandboxes
    """
    from multicut.webenv.server.session_api import app as web_app

    logging.info("Session API setup complete!")

    return web_app
