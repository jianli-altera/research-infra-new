#!/usr/bin/env python3
"""
Shared Modal app configuration for all cron jobs in the fundamental-ocean repository.

This module provides:
- Common Modal app instance
- Shared image with all necessary dependencies
- Common volumes for persistent storage
- Shared secrets configuration
"""

import modal
from modal import Image, Volume  # type: ignore

# Create base image with all common dependencies
base_image = (
    Image.debian_slim(python_version="3.11")
    # Install all required dependencies from fundamental-ocean package
    .pip_install_from_pyproject("fundamental-ocean/pyproject.toml")
    # Add the fundamental_ocean package source
    .add_local_python_source("fundamental_ocean")
)


# Define shared volumes
trace_volume = Volume.from_name("langsmith-traces", create_if_missing=True)
benchmark_volume = Volume.from_name("benchmark-data", create_if_missing=True)
export_volume = Volume.from_name("export-data", create_if_missing=True)

# Define common secrets that cron jobs will use
# These need to be created in Modal dashboard before deployment
# Note: environment_name omitted so Modal uses deployment environment
LANGSMITH_SECRET = modal.Secret.from_name(
    "langsmith-secret", required_keys=["LANGCHAIN_API_KEY", "LANGSMITH_API_KEY"]
)
# POSTGRES_PASSWORD is included in googlecloud-secret
POSTGRES_SECRET = modal.Secret.from_name(
    "googlecloud-secret",
    required_keys=[
        "GOOGLE_ACCESS_KEY_ID",
        "GOOGLE_ACCESS_KEY_SECRET",
        "POSTGRES_PASSWORD",
    ],
)
GCS_SECRET = modal.Secret.from_name(
    "googlecloud-secret",
    required_keys=[
        "GOOGLE_ACCESS_KEY_ID",
        "GOOGLE_ACCESS_KEY_SECRET",
        "POSTGRES_PASSWORD",
    ],
)
