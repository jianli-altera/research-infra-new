#!/usr/bin/env python3
"""
Configuration for CloudSQL and GCS connections.

This module provides fixed default values that can be overridden
in the Ocean TOML configuration file (~/.ocean/config.toml).
"""

from pathlib import Path
from typing import Dict, Any
import toml

# Fixed default configuration values
# These will be used if no config.toml exists or specific values are not set
DEFAULT_CLOUDSQL_CONFIG = {
    "host": "34.187.155.101",
    "port": 5432,
    "database": "postgres",
    "user": "postgres",
    "password": "J|erJ;t{3o}IE,}V",
}

# Default GCS Configuration
DEFAULT_GCS_BUCKET = "shortcut_bg_task"
DEFAULT_GCS_TASK_PREFIX = "task/"


def _load_config() -> Dict[str, Any]:
    """Load configuration from ~/.ocean/config.toml if it exists."""
    config_path = Path.home() / ".ocean" / "config.toml"

    if config_path.exists():
        try:
            return toml.load(config_path)
        except Exception:
            # If there's an error loading the config, fall back to defaults
            return {}

    return {}


# Load configuration once at module import
_config = _load_config()

# Extract CloudSQL configuration from TOML or use defaults
_cloudsql_section = _config.get("cloudsql", {})
CLOUDSQL_CONFIG = {
    "host": _cloudsql_section.get("host", DEFAULT_CLOUDSQL_CONFIG["host"]),
    "port": _cloudsql_section.get("port", DEFAULT_CLOUDSQL_CONFIG["port"]),
    "database": _cloudsql_section.get("database", DEFAULT_CLOUDSQL_CONFIG["database"]),
    "user": _cloudsql_section.get("user", DEFAULT_CLOUDSQL_CONFIG["user"]),
    "password": _cloudsql_section.get("password", DEFAULT_CLOUDSQL_CONFIG["password"]),
}

# Build connection string
CLOUDSQL_CONNECTION_STRING = f"postgresql://{CLOUDSQL_CONFIG['user']}:{CLOUDSQL_CONFIG['password']}@{CLOUDSQL_CONFIG['host']}:{CLOUDSQL_CONFIG['port']}/{CLOUDSQL_CONFIG['database']}"

# Extract GCS configuration from TOML or use defaults
_gcs_section = _config.get("gcs", {})
GCS_BUCKET = _gcs_section.get("bucket", DEFAULT_GCS_BUCKET)
GCS_TASK_PREFIX = _gcs_section.get("task_prefix", DEFAULT_GCS_TASK_PREFIX)


def get_database_url() -> str:
    """
    Get database connection URL.

    Returns:
        Database URL string from config.toml or defaults

    Note:
        This reads from ~/.ocean/config.toml if it exists,
        otherwise returns the default connection string.
    """
    return CLOUDSQL_CONNECTION_STRING


def get_gcs_bucket() -> str:
    """
    Get GCS bucket name.

    Returns:
        GCS bucket name from config.toml or default

    Note:
        This reads from ~/.ocean/config.toml if it exists,
        otherwise returns the default bucket.
    """
    return GCS_BUCKET


def get_gcs_task_prefix() -> str:
    """
    Get GCS task prefix.

    Returns:
        GCS task prefix from config.toml or default

    Note:
        This reads from ~/.ocean/config.toml if it exists,
        otherwise returns the default prefix.
    """
    return GCS_TASK_PREFIX
