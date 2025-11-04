"""
Modal app naming utilities with automatic username prefixing for local development.

This module provides functions to generate appropriate Modal app names based on:
- Environment (dev vs prod)
- Username (for local dev isolation)
- Base app name

Key features:
- Default to dev mode (safe by default)
- Automatic username prefix in dev: "{username}-appname"
- Production uses bare names: "appname"
- Handles Modal container environment correctly
"""

import os
import getpass
from typing import Dict, Optional

import modal

from .config import WORKSPACE_CONFIG


def get_username() -> str:
    """
    Get current username for prefixing local dev deployments.

    Returns:
        Username in lowercase with spaces/underscores replaced by hyphens

    Note:
        This may return 'root' inside Modal containers. The calling code
        should check if running in a Modal container before using username.
    """
    return getpass.getuser().lower().replace(" ", "-").replace("_", "-")


def is_local_dev() -> bool:
    """
    Determine if we're in local development mode.

    Returns:
        True unless ENV is explicitly set to 'prod' or 'production'

    Default: True (dev mode - safe by default, explicit prod opt-in)

    Examples:
        ENV not set -> True (dev)
        ENV=dev -> True
        ENV=prod -> False
    """
    env = os.getenv("ENV", "dev").lower()
    return env not in ("prod", "production")


def _is_modal_container() -> bool:
    """
    Check if code is running inside a Modal container.

    Modal sets MODAL_IMAGE_ID during image build and runtime.
    In containers, we should NOT add username prefix (would be "root-")

    Returns:
        True if running in Modal container
    """
    return os.getenv("MODAL_IMAGE_ID") is not None


def get_app_name(base_name: str) -> str:
    """
    Get the appropriate Modal app name with optional username or prod prefix.

    Args:
        base_name: Base app name (e.g., "ocean-kraken")

    Returns:
        App name, prefixed with username if in dev mode (default) or "prod-" if in production

    Examples:
        # Dev mode (default, or ENV=dev) - local machine
        get_app_name("ocean-kraken") -> "roshni-ocean-kraken"

        # Dev mode - inside Modal container (ENV=dev)
        get_app_name("ocean-kraken") -> "roshni-ocean-kraken"

        # Production (ENV=prod)
        get_app_name("ocean-kraken") -> "prod-ocean-kraken"

    Environment Variables:
        ENV: Set to 'prod' or 'production' for production mode
        DEPLOY_USERNAME: Username of deployer (set by create_env_secret in dev mode)
        MODAL_IMAGE_ID: Set by Modal in containers (auto-detected)
    """
    # Production mode: prepend "prod-" prefix
    if not is_local_dev():
        return f"prod-{base_name}"

    # Dev mode: add username prefix
    # Check for DEPLOY_USERNAME env var first (set by CI or create_env_secret)
    # This allows CI to override the username prefix (e.g., pr-check-12345)
    username = os.getenv("DEPLOY_USERNAME", "")

    if not username:
        # Inside Modal containers, DEPLOY_USERNAME should be set
        if _is_modal_container():
            raise RuntimeError(
                f"Dev mode detected (ENV={os.getenv('ENV', 'dev')}) but DEPLOY_USERNAME not set in Modal container. "
                f"This usually means the Modal app was not deployed with create_env_secret(). "
                f"Cannot determine correct app name for '{base_name}'."
            )
        # Outside Modal, use getpass.getuser()
        username = get_username()

    return f"{username}-{base_name}"


def get_workspace(base_name: str) -> str:
    """
    Get the Modal workspace for an app.

    Args:
        base_name: Base app name (without username prefix)

    Returns:
        Workspace name: "shortcut"

    Raises:
        KeyError: If app name not found in WORKSPACE_CONFIG

    Examples:
        get_workspace("ocean-kraken") -> "shortcut"
        get_workspace("ocean-processing") -> "shortcut"
    """
    if base_name not in WORKSPACE_CONFIG:
        raise KeyError(
            f"Unknown app name: {base_name}. "
            f"Available apps: {list(WORKSPACE_CONFIG.keys())}"
        )
    return WORKSPACE_CONFIG[base_name]["workspace"]


def get_modal_environment(base_name: str) -> str:
    """
    Get the Modal environment name for an app.

    This returns the Modal-specific environment (e.g., 'longdev')
    for deploying to Modal.com, which is separate from the application
    environment (dev/prod) returned by env_utils.get_environment().

    Args:
        base_name: Base app name (without username prefix)

    Returns:
        Modal environment name: "longdev"

    Raises:
        KeyError: If app name not found in WORKSPACE_CONFIG

    Examples:
        get_modal_environment("ocean-kraken") -> "longdev"
        get_modal_environment("ocean-processing") -> "longdev"
    """
    if base_name not in WORKSPACE_CONFIG:
        raise KeyError(
            f"Unknown app name: {base_name}. "
            f"Available apps: {list(WORKSPACE_CONFIG.keys())}"
        )
    return WORKSPACE_CONFIG[base_name]["environment"]


def get_modal_url(base_name: str, function_name: str) -> str:
    """
    Construct the full Modal URL for a service endpoint.

    This handles the full URL construction including workspace, environment,
    app name (with username prefix in dev), and function name.

    URL Format: https://{workspace}-{environment}--{app-name}-{function-name}.modal.run

    Args:
        base_name: Base app name (e.g., "ocean-kraken")
        function_name: Modal function name (e.g., "run-analysis")

    Returns:
        Full Modal URL for the service endpoint

    Examples:
        # In dev (username=alice):
        get_modal_url("ocean-kraken", "run-analysis")
        -> "https://shortcut-longdev--alice-ocean-kraken-run-analysis.modal.run"

        # In prod:
        get_modal_url("ocean-kraken", "run-analysis")
        -> "https://shortcut-longdev--ocean-kraken-run-analysis.modal.run"

        get_modal_url("ocean-processing", "process-data")
        -> "https://shortcut-longdev--ocean-processing-process-data.modal.run"
    """
    app_name = get_app_name(base_name)
    workspace = get_workspace(base_name)
    environment = get_modal_environment(base_name)
    return f"https://{workspace}-{environment}--{app_name}-{function_name}.modal.run"


def create_env_secret(*secrets: modal.Secret, **extra_vars: str) -> list[modal.Secret]:
    """
    Create environment secret and combine with other Modal secrets.

    This ensures all Modal containers know which environment they're running in
    and provides a convenient way to bundle commonly-used secrets together.

    Args:
        *secrets: Additional Modal Secret objects to include (e.g., ANTHROPIC_SECRET, GCS_SECRET)
        **extra_vars: Additional environment variables to include in the env secret

    Returns:
        List of modal.Secret objects with env_secret first, followed by any additional secrets

    Examples:
        # Basic usage - just ENV variable
        secrets = create_env_secret()

        # With additional app-specific environment variables
        secrets = create_env_secret(
            PROCESSING_MODE="batch",
            MAX_WORKERS="10"
        )

        # With other Modal secrets included
        from fundamental_ocean.utils.modal_utils import ANTHROPIC_SECRET, GCS_SECRET
        secrets = create_env_secret(
            ANTHROPIC_SECRET,
            GCS_SECRET,
            PROCESSING_MODE="batch"
        )
    """
    env_dict = {"ENV": os.getenv("ENV", "dev")}

    # In dev mode, pass the deployer's username so Modal containers can construct
    # correct app names when calling other services (e.g., kraken calling ocean-kraken)
    if is_local_dev():
        env_dict["DEPLOY_USERNAME"] = get_username()

    env_dict.update(extra_vars)
    env_secret = modal.Secret.from_dict(env_dict)
    return [env_secret, *secrets]
