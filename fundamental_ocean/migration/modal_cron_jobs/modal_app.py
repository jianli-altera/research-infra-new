#!/usr/bin/env python3
"""
Shared Modal app configuration for all cron jobs in the fundamental-ocean repository.

This module provides:
- Common Modal app instance
- Shared image with all necessary dependencies
- Common volumes for persistent storage
- Shared secrets configuration
"""

from modal import App, Secret, Volume, Image  # type: ignore

# Create base image with all common dependencies
base_image = (
    Image.debian_slim(python_version="3.11")
    # Install all required dependencies
    .pip_install_from_pyproject("pyproject.toml")
    # Install additional dependencies for cron jobs
    .pip_install(
        "google-cloud-storage>=2.10.0",  # For GCS operations
    )
    # Add the fundamental_ocean package
    .add_local_python_source("fundamental_ocean")
    .add_local_file(
        local_path="fundamental_ocean/models/schema.sql",
        remote_path="/root/fundamental_ocean/models/schema.sql",
    )
)

# Create the main Modal app that will be shared across all cron jobs
app = App("fundamental-ocean-cron", image=base_image)

# Define shared volumes
trace_volume = Volume.from_name("langsmith-traces", create_if_missing=True)
benchmark_volume = Volume.from_name("benchmark-data", create_if_missing=True)
export_volume = Volume.from_name("export-data", create_if_missing=True)

# Define common secrets that cron jobs will use
# These need to be created in Modal dashboard before deployment
LANGSMITH_SECRET = Secret.from_name("langsmith")
POSTGRES_SECRET = Secret.from_name("postgres")
GCS_SECRET = Secret.from_name("gcs")
