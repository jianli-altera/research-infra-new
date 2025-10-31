"""
Benchmarking-specific Modal utilities.

Wraps fundamental-ocean's Modal utilities with benchmarking-specific configuration.
"""

from fundamental_ocean.modal_utils.app_names import (
    get_app_name as _get_app_name,
    get_username,
    is_local_dev,
)
from benchmarking.deployment.modal_config import WORKSPACE_CONFIG


def get_app_name(base_name: str) -> str:
    """
    Get the appropriate Modal app name with optional username prefix.

    This is a passthrough to fundamental_ocean's get_app_name for consistency.

    Args:
        base_name: Base app name (e.g., "benchmark-service")

    Returns:
        App name, prefixed with username if in dev mode
    """
    return _get_app_name(base_name)


def get_workspace(base_name: str) -> str:
    """
    Get the Modal workspace for a benchmarking app.

    Args:
        base_name: Base app name (without username prefix)

    Returns:
        Workspace name: "shortcut"

    Raises:
        KeyError: If app name not found in WORKSPACE_CONFIG
    """
    if base_name not in WORKSPACE_CONFIG:
        raise KeyError(
            f"Unknown app name: {base_name}. "
            f"Available apps: {list(WORKSPACE_CONFIG.keys())}"
        )
    return WORKSPACE_CONFIG[base_name]["workspace"]


def get_modal_environment(base_name: str) -> str:
    """
    Get the Modal environment name for a benchmarking app.

    Args:
        base_name: Base app name (without username prefix)

    Returns:
        Modal environment name: "longdev"

    Raises:
        KeyError: If app name not found in WORKSPACE_CONFIG
    """
    if base_name not in WORKSPACE_CONFIG:
        raise KeyError(
            f"Unknown app name: {base_name}. "
            f"Available apps: {list(WORKSPACE_CONFIG.keys())}"
        )
    return WORKSPACE_CONFIG[base_name]["environment"]


def get_modal_url(base_name: str, function_name: str) -> str:
    """
    Construct the full Modal URL for a benchmarking service endpoint.

    URL Format: https://{workspace}-{environment}--{app-name}-{function-name}.modal.run

    Args:
        base_name: Base app name (e.g., "benchmark-service")
        function_name: Modal function name (e.g., "benchmark-api")

    Returns:
        Full Modal URL for the service endpoint

    Examples:
        # In dev (username=alice):
        get_modal_url("benchmark-service", "benchmark-api")
        -> "https://shortcut-longdev--alice-benchmark-service-benchmark-api.modal.run"

        # In prod:
        get_modal_url("benchmark-service", "benchmark-api")
        -> "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
    """
    app_name = get_app_name(base_name)
    workspace = get_workspace(base_name)
    environment = get_modal_environment(base_name)
    return f"https://{workspace}-{environment}--{app_name}-{function_name}.modal.run"
