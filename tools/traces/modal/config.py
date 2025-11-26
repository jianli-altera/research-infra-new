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
)

# GCS secret - reuse existing googlecloud-secret from Modal dashboard
# This secret should contain:
#   - GOOGLE_ACCESS_KEY_ID (GCS HMAC access key)
#   - GOOGLE_ACCESS_KEY_SECRET (GCS HMAC secret key)
GCS_SECRET = modal.Secret.from_name(
    "googlecloud-secret",
    required_keys=[
        "GOOGLE_ACCESS_KEY_ID",
        "GOOGLE_ACCESS_KEY_SECRET",
    ],
)

# Constants for bucket configuration
INPUT_BUCKET = "langsmith-traces-prod"
OUTPUT_BUCKET = "conversation-traces-prod"

# Modal workspace configuration (shortcut/longdev environment)
WORKSPACE = "shortcut"
ENVIRONMENT = "longdev"
