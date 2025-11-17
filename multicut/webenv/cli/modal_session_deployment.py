"""
Modal Deployment for Session Management API.

The session API is the api server that allow users to create and manage spreadsheet sessions.
Each SpreadJS session is a Modal sandbox that runs the spreadjs_env_app.py service.

Deploys the session management FastAPI app to Modal

```
modal deploy multicut/webenv/cli/modal_session_deployment.py
```
"""

import getpass
import logging
import os
from pathlib import Path

import modal

import multicut.agent_proxy
import multicut.webenv
from multicut.webenv.server.modal_utils import better_auth_secret, vercel_secret

logging.basicConfig(level=logging.INFO)


def get_app_name(base_name: str) -> str:
    """
    Get the appropriate Modal app name with optional username prefix.

    Returns app name prefixed with username in dev mode (default) or "prod-" in production.
    """
    env = os.getenv("ENV", "dev").lower()
    is_prod = env in ("prod", "production")

    if is_prod:
        return f"prod-{base_name}"

    # Dev mode: add username prefix
    username = os.getenv("DEPLOY_USERNAME")
    if not username:
        username = getpass.getuser().lower().replace(" ", "-").replace("_", "-")

    return f"{username}-{base_name}"


# Create Modal app with username prefix in dev mode
SESSION_API_APP_NAME = get_app_name("spreadsheet-session-api")
app = modal.App(SESSION_API_APP_NAME)

# Build image with dependencies
session_api_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install_from_pyproject(Path(__file__).parent.parent / "pyproject.toml")
    .pip_install_from_pyproject(
        Path(__file__).parent.parent.parent / "agent_proxy/pyproject.toml"
    )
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
    .add_local_python_source(
        multicut.agent_proxy.__name__,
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
    secrets=[vercel_secret, better_auth_secret],
    # Note: The session API respects the agent_url provided by clients in their requests.
    # When use_proxy=True, clients should provide their session API URL in agent_url,
    # and the API will construct the full proxy path: {agent_url}/sessions/{session_id}/agents
)
@modal.asgi_app()
def session_api():
    """
    FastAPI app for managing spreadsheet sessions via Modal sandboxes.

    This service now acts as a proxy layer between clients and sandboxes,
    hiding unreliable tunnel URLs and providing stable agent endpoints.
    """
    from multicut.webenv.server.session_api import app as web_app

    logging.info("Session API setup complete!")

    return web_app
