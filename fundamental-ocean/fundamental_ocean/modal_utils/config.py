"""
Modal workspace and environment configuration.

This module defines the mapping between app names and their
Modal workspace/environment settings.
"""

from typing import Dict, TypedDict


class WorkspaceConfig(TypedDict):
    """Configuration for a Modal app's workspace and environment."""

    workspace: str
    environment: str


# Workspace and environment mapping for all Modal apps
# This is the single source of truth for Modal deployment configuration
WORKSPACE_CONFIG: Dict[str, WorkspaceConfig] = {
    # Benchmarking apps go to shortcut workspace
    "benchmark-service": {"workspace": "shortcut", "environment": "longdev"},
    "verification-api": {"workspace": "shortcut", "environment": "longdev"},
    "external-benchmark-api": {"workspace": "shortcut", "environment": "longdev"},
    # Ocean apps
    "ocean-kraken": {"workspace": "fairies", "environment": "training2"},
    "ocean-processing": {"workspace": "shortcut", "environment": "longdev"},
    "fundamental-ocean-validation-cron": {
        "workspace": "shortcut",
        "environment": "longdev",
    },
    "fundamental-ocean-cron": {"workspace": "shortcut", "environment": "longdev"},
}
