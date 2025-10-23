#!/usr/bin/env python3
"""
Shared Modal app configuration for all cron jobs in the fundamental-ocean repository.

This module provides:
- Common Modal app instance
- Shared image with all necessary dependencies
- Common volumes for persistent storage
- Shared secrets configuration
"""

from modal import Image, Secret, Volume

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
LANGSMITH_SECRET = Secret.from_name("langsmith-secret")
# POSTGRES_PASSWORD is included in gcp-credentials secret
POSTGRES_SECRET = Secret.from_name("gcp-credentials")
GCS_SECRET = Secret.from_name("gcp-credentials")
ANTHROPIC_SECRET = Secret.from_name("anthropic-api-key")
GCS_KRAKEN_SECRET = Secret.from_name("gcs-kraken-credentials")
