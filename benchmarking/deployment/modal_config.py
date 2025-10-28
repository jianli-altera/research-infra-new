"""
Modal workspace and environment configuration for benchmarking services.

This module defines the mapping between benchmarking app names and their
Modal workspace/environment settings.
"""

from typing import Dict, TypedDict

from benchmarking.deployment.modal_constants import (
    BENCHMARK_SERVICE,
    VERIFICATION_API,
    EXTERNAL_BENCHMARK_API,
)


class WorkspaceConfig(TypedDict):
    """Configuration for a Modal app's workspace and environment."""

    workspace: str
    environment: str


# Internal constants for benchmarking workspace and environment
_WORKSPACE = "shortcut"
_ENVIRONMENT = "longdev"

# Workspace and environment mapping for benchmarking Modal apps
# All benchmarking services use the same workspace and environment
WORKSPACE_CONFIG: Dict[str, WorkspaceConfig] = {
    BENCHMARK_SERVICE: {"workspace": _WORKSPACE, "environment": _ENVIRONMENT},
    VERIFICATION_API: {"workspace": _WORKSPACE, "environment": _ENVIRONMENT},
    EXTERNAL_BENCHMARK_API: {"workspace": _WORKSPACE, "environment": _ENVIRONMENT},
}
