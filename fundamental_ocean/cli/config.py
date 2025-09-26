#!/usr/bin/env python3
"""
Configuration management for the database query CLI.
"""

import os
from typing import Optional
from pathlib import Path

# Load .env file automatically
try:
    from dotenv import load_dotenv

    # Look for .env file in current directory, then parent directories
    dotenv_path = Path.cwd() / ".env"
    if not dotenv_path.exists():
        # Try parent directories (useful when running from subdirectories)
        for parent in Path.cwd().parents:
            potential_dotenv = parent / ".env"
            if potential_dotenv.exists():
                dotenv_path = potential_dotenv
                break

    if dotenv_path.exists():
        load_dotenv(dotenv_path)
        import sys

        print(f"📋 Loaded environment variables from {dotenv_path}", file=sys.stderr)
    else:
        import sys

        print(
            "⚠️  No .env file found. Using system environment variables only.",
            file=sys.stderr,
        )
except ImportError:
    import sys

    print(
        "⚠️  python-dotenv not installed. Using system environment variables only.",
        file=sys.stderr,
    )
except Exception as e:
    import sys

    print(f"⚠️  Error loading .env file: {e}", file=sys.stderr)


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
    "GCS_BUCKET": "shortcut_bg_task",
    "GCS_TASK_PREFIX": "task/",
}


def get_gcs_bucket() -> str:
    """Get GCS bucket name from environment or config."""
    bucket = get_config_value("GCS_BUCKET", DEFAULT_CONFIG["GCS_BUCKET"])
    if not bucket or bucket == "your-gcs-bucket":
        # If not set or still default, return None to indicate missing config
        return DEFAULT_CONFIG["GCS_BUCKET"]
    return bucket


def get_gcs_task_prefix() -> str:
    """Get GCS task prefix from environment or config."""
    return get_config_value("GCS_TASK_PREFIX", DEFAULT_CONFIG["GCS_TASK_PREFIX"])
