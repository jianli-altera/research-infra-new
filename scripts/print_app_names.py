#!/usr/bin/env python3
"""Print deployed Modal app names.

This script provides app name resolution for deployment scripts.
It uses the existing Python modules to avoid code duplication.

Usage:
    # Print all deployed app names
    python scripts/print_app_names.py

    # Print a specific app name (for use in shell variables)
    python scripts/print_app_names.py benchmark-service
    python scripts/print_app_names.py ocean-kraken
"""
import sys
import os
from pathlib import Path

# Add project root to path so we can import the modules
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from benchmarking.deployment.modal_constants import (
    BENCHMARK_SERVICE,
    VERIFICATION_API,
    EXTERNAL_BENCHMARK_API,
)
from benchmarking.deployment.modal_utils import get_app_name as get_benchmark_app_name
from fundamental_ocean.modal_utils.app_names import get_app_name


# Map of display names to base names for all deployed apps
APPS = [
    (BENCHMARK_SERVICE, "SHORTCUT_RUNNER_APP_NAME"),
    (VERIFICATION_API, "VERIFICATION_APP_NAME"),
    (EXTERNAL_BENCHMARK_API, None),
    ("ocean-kraken", None),
    ("fundamental-ocean-cron", None),
    ("spreadsheet-session-api", None),
]


def get_resolved_app_name(base_name: str, env_var: str = None) -> str:
    """
    Get the resolved app name, checking for environment variable override first.

    Args:
        base_name: Base app name (e.g., "benchmark-service")
        env_var: Optional environment variable name to check for override

    Returns:
        Resolved app name with appropriate prefix
    """
    # Check for environment variable override (for CI)
    if env_var:
        override = os.getenv(env_var)
        if override:
            return override

    # Use benchmarking-specific logic for benchmark apps
    if base_name in (BENCHMARK_SERVICE, VERIFICATION_API, EXTERNAL_BENCHMARK_API):
        return get_benchmark_app_name(base_name)

    # Use fundamental-ocean logic for ocean apps
    return get_app_name(base_name)


def main():
    if len(sys.argv) > 1:
        # Print single app name (for shell variables)
        base_name = sys.argv[1]

        # Find the env var override if it exists
        env_var = None
        for app_base, app_env_var in APPS:
            if app_base == base_name:
                env_var = app_env_var
                break

        print(get_resolved_app_name(base_name, env_var))
    else:
        # Print all apps (for display)
        for base_name, env_var in APPS:
            resolved_name = get_resolved_app_name(base_name, env_var)
            print(f"  • {resolved_name}")


if __name__ == "__main__":
    main()
