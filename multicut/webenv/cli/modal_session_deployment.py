"""
Modal Deployment for Session Management API.

The session API is the api server that allow users to create and manage spreadsheet sessions.
Each SpreadJS session is a Modal sandbox that runs the spreadjs_env_app.py service.

Deploys the session management FastAPI app to Modal

```
modal deploy multicut/webenv/cli/modal_session_deployment.py
```
"""

import logging
from pathlib import Path

import modal

import multicut.webenv
from multicut.webenv.server.modal_utils import vercel_secret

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
    secrets=[vercel_secret],
)
@modal.asgi_app()
def session_api():
    """
    FastAPI app for managing spreadsheet sessions via Modal sandboxes
    """
    from multicut.webenv.server.session_api import app as web_app

    logging.info("Session API setup complete!")

    return web_app
