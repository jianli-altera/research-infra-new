"""
Modal Deployment for Session Management API.

The session API is the api server that allow users to create and manage spreadsheet sessions.
Each session is a Modal sandbox that runs either:
- spreadjs_env_app.py (SpreadJS browser automation)
- excel/env_app.py (Excel Online browser automation)

Deploys the session management FastAPI app to Modal

```
modal deploy shortcut_webenv/webenv/cli/modal_session_deployment.py
```
"""

import getpass
import logging
import os

import modal

import webenv
from webenv._paths import AUTH_EXCEL_DIR, PYPROJECT_PATH
from webenv.server.modal_utils import better_auth_secret, vercel_secret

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
SESSION_API_APP_NAME = get_app_name("spreadsheet-session")
app = modal.App(SESSION_API_APP_NAME)


def _build_session_api_image() -> modal.Image:
    """Build the session API image with all dependencies."""
    image = (
        modal.Image.debian_slim(python_version="3.12")
        .pip_install_from_pyproject(PYPROJECT_PATH)
        .env({"PYTHONUNBUFFERED": "1"})
        .add_local_python_source(
            webenv.__name__,
            ignore=[
                "*.md",
                "__pycache__/**",
                ".venv/**",
                "uv.lock",
                "cli/**",
                "examples/**",
            ],
        )
        .add_local_file(
            # Copy pyproject.toml to /root for sandbox image builds that run on Modal
            PYPROJECT_PATH,
            "/root/pyproject.toml",
        )
    )

    # Add Excel auth files if they exist (for build_excel_sandbox_image() on Modal)
    if AUTH_EXCEL_DIR.exists():
        image = image.add_local_dir(str(AUTH_EXCEL_DIR), "/root/.auth-excel")

    return image


session_api_image = _build_session_api_image()


@app.function(
    image=session_api_image,
    timeout=3600,  # 1 hour timeout for long-running operations
    secrets=[vercel_secret, better_auth_secret],
    # Note: The session API respects the agent_url provided by clients in their requests.
    # When use_proxy=True, clients should provide their session API URL in agent_url,
    # and the API will construct the full proxy path: {agent_url}/sessions/{session_id}/agents
)
@modal.concurrent(max_inputs=50, target_inputs=30)
@modal.asgi_app()
def api():
    """
    FastAPI app for managing spreadsheet sessions via Modal sandboxes.

    This service now acts as a proxy layer between clients and sandboxes,
    hiding unreliable tunnel URLs and providing stable agent endpoints.
    """
    from webenv.server.session_api import app as web_app

    logging.info("Session API setup complete!")

    return web_app
