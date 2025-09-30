#!/usr/bin/env python3
"""
Configuration for CloudSQL and GCS connections.
"""

import os
from typing import Optional
from pathlib import Path
from dotenv import load_dotenv

# Load .env file automatically
try:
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

# CloudSQL Configuration for shortcut-infra
CLOUDSQL_CONFIG = {
    "host": os.getenv("DB_HOST", "34.187.155.101"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "database": os.getenv("DB_NAME", "postgres"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "J|erJ;t{3o}IE,}V"),
}

# Connection string
CLOUDSQL_CONNECTION_STRING = f"postgresql://{CLOUDSQL_CONFIG['user']}:{CLOUDSQL_CONFIG['password']}@{CLOUDSQL_CONFIG['host']}:{CLOUDSQL_CONFIG['port']}/{CLOUDSQL_CONFIG['database']}"

# GCS Configuration
GCS_BUCKET = os.getenv("GCS_BUCKET", "shortcut_bg_task")

# Task folder prefix in GCS
GCS_TASK_PREFIX = os.getenv("GCS_TASK_PREFIX", "task/")


def get_database_url() -> Optional[str]:
    """
    Get database connection URL from environment variables.

    Returns:
        Database URL string or None if not configured

    Environment Variables:
        DATABASE_URL: Full PostgreSQL connection string (takes precedence)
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

    # Otherwise return the constructed connection string
    return CLOUDSQL_CONNECTION_STRING


def get_config_value(key: str, default: Optional[str] = None) -> Optional[str]:
    """Get configuration value from environment variables."""
    return os.getenv(key, default)


def get_gcs_bucket() -> str:
    """Get GCS bucket name from environment or config."""
    return GCS_BUCKET


def get_gcs_task_prefix() -> str:
    """Get GCS task prefix from environment or config."""
    return GCS_TASK_PREFIX
