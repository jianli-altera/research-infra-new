#!/usr/bin/env python3
"""
Configuration management for the database query CLI.
"""

import os
from typing import Optional


def get_database_url() -> Optional[str]:
    """
    Get database connection URL from environment variables.

    Returns:
        Database URL string or None if not configured

    Environment Variables:
        DATABASE_URL: Full PostgreSQL connection string
        OR individual components:
        DB_HOST: Database host
        DB_PORT: Database port (default: 5432)
        DB_NAME: Database name (default: postgres)
        DB_USER: Database user
        DB_PASSWORD: Database password
    """
    # Try full connection string first
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return database_url

    # Build from individual components
    host = os.getenv("DB_HOST")
    port = os.getenv("DB_PORT", "5432")
    database = os.getenv("DB_NAME", "postgres")
    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")

    if not all([host, user, password]):
        return None

    return f"postgresql://{user}:{password}@{host}:{port}/{database}"


def get_config_value(key: str, default: Optional[str] = None) -> Optional[str]:
    """Get configuration value from environment variables."""
    return os.getenv(key, default)


# Default configuration
DEFAULT_CONFIG = {
    "GCS_BUCKET": "your-gcs-bucket",
    "GCS_TASK_PREFIX": "task/",
}


def get_gcs_bucket() -> str:
    """Get GCS bucket name from environment or config."""
    return get_config_value("GCS_BUCKET", DEFAULT_CONFIG["GCS_BUCKET"])


def get_gcs_task_prefix() -> str:
    """Get GCS task prefix from environment or config."""
    return get_config_value("GCS_TASK_PREFIX", DEFAULT_CONFIG["GCS_TASK_PREFIX"])
