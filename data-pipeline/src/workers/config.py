"""
Modal configuration for trace conversion.

This module provides:
- Common Modal app instance
- Shared image with all necessary dependencies
- Shared secrets configuration for GCS access
"""

import modal

# Modal app for trace conversion
app = modal.App("trace-conversation-processor")

# Create base image with all required dependencies
trace_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
    "pyarrow>=14.0.0",
    "pytz>=2024.1",
    "google-cloud-storage>=2.14.0",
    "boto3>=1.34.0",
    "botocore>=1.34.0",
)

# GCS secret - use gcs-training-data-secret from Modal dashboard (longdev env)
# This secret should contain:
#   - GOOGLE_ACCESS_KEY_ID (GCS HMAC access key)
#   - GOOGLE_ACCESS_KEY_SECRET (GCS HMAC secret key)
GCS_SECRET = modal.Secret.from_name(
    "gcs-training-data-secret",
    required_keys=[
        "GOOGLE_ACCESS_KEY_ID",
        "GOOGLE_ACCESS_KEY_SECRET",
    ],
)

# LangSmith secret for API access
# This secret should contain:
#   - LANGSMITH_API_KEY (LangSmith API key)
#   - PROD_WORKSPACE_ID (LangSmith workspace/tenant ID for production)
#   - STAGING_WORKSPACE_ID (LangSmith workspace/tenant ID for staging)
#   - LONGCUT_STAGING_PROJECT_ID (Project ID for longcut-staging)
LANGSMITH_SECRET = modal.Secret.from_name(
    "langsmith-secret",
    required_keys=["LANGSMITH_API_KEY"],
)

# Constants for bucket configuration
# Using shortcut-training-data bucket in fundamental-labs GCP project for testing
INPUT_BUCKET = "shortcut-training-data"
OUTPUT_BUCKET = "conversation-traces-prod"

# Modal workspace configuration (shortcut/longdev environment)
WORKSPACE = "shortcut"
ENVIRONMENT = "longdev"
