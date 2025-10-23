#!/usr/bin/env python3
"""
Configuration for CloudSQL and GCS connections.

This module provides environment-aware configuration with:
- Schema-based isolation (dev/public)
- Environment-specific GCS paths
- Safe defaults for local development

Configuration precedence:
1. Environment variables (ENV, DATABASE_URL)
2. ~/.ocean/config.toml
3. Built-in defaults
"""

import os
from pathlib import Path
from typing import Dict, Any
import toml

from fundamental_ocean.env_utils import get_environment as _get_environment, get_schema as _get_schema

# ============================================================================
# ENVIRONMENT DETECTION
# ============================================================================
# Using shared utilities from env_utils to avoid duplication

# Module-level constants computed once at import
ENVIRONMENT = _get_environment()
SCHEMA = _get_schema(ENVIRONMENT)

# ============================================================================
# DATABASE CONFIGURATION
# ============================================================================

# Fixed default configuration values
# These will be used if no config.toml exists or specific values are not set
DEFAULT_CLOUDSQL_CONFIG = {
    "host": "34.169.139.232",
    "port": 5432,
    "database": "postgres",
    "user": "postgres",
    "password": "J|erJ;t{3o}IE,}V",
}

# ============================================================================
# GCS CONFIGURATION
# ============================================================================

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

# Build connection string with schema-specific search_path
# The search_path ensures queries automatically target the correct schema
# Format: schema,public (so extensions in public schema remain accessible)
def _build_connection_string() -> str:
    """Build PostgreSQL connection string with schema routing."""
    base_url = (
        f"postgresql://{CLOUDSQL_CONFIG['user']}:{CLOUDSQL_CONFIG['password']}"
        f"@{CLOUDSQL_CONFIG['host']}:{CLOUDSQL_CONFIG['port']}/{CLOUDSQL_CONFIG['database']}"
    )

    # Add search_path parameter for non-public schemas
    if SCHEMA != "public":
        # URL-encode the search_path: schema,public
        # %3D is '=', %2C is ','
        search_path = f"{SCHEMA},public"
        return f"{base_url}?options=-csearch_path%3D{search_path.replace(',', '%2C')}"

    return base_url


CLOUDSQL_CONNECTION_STRING = _build_connection_string()

# Extract GCS configuration from TOML or use defaults
_gcs_section = _config.get("gcs", {})
GCS_BUCKET = _gcs_section.get("bucket", DEFAULT_GCS_BUCKET)

# Add environment prefix to GCS paths for dev isolation
# Production: task/
# Development: dev/task/
_base_task_prefix = _gcs_section.get("task_prefix", DEFAULT_GCS_TASK_PREFIX)
if ENVIRONMENT == "prod":
    GCS_TASK_PREFIX = _base_task_prefix
else:
    GCS_TASK_PREFIX = f"{ENVIRONMENT}/{_base_task_prefix}"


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
    Get GCS task prefix with environment awareness.

    Returns:
        GCS task prefix from config.toml or default
        - Dev: 'dev/task/'
        - Prod: 'task/'

    Note:
        This reads from ~/.ocean/config.toml if it exists,
        otherwise returns the environment-aware default prefix.

        **Currently not used by services** - all GCS operations use
        hardcoded 'task/' or 'benchmark_runs/' paths. This function
        provides the infrastructure for future GCS path isolation.

        To implement GCS isolation, services should import and use this
        function instead of hardcoding paths.
    """
    return GCS_TASK_PREFIX


def get_environment() -> str:
    """
    Get current environment.

    Returns:
        'dev' or 'prod'
    """
    return ENVIRONMENT


def get_schema() -> str:
    """
    Get current database schema.

    Returns:
        'dev' or 'public'
    """
    return SCHEMA


def get_environment_info() -> Dict[str, Any]:
    """
    Get complete environment configuration for debugging.

    Returns:
        Dictionary with environment, schema, database, and GCS config

    Example:
        >>> info = get_environment_info()
        >>> print(info['environment'])  # 'dev' or 'prod'
        >>> print(info['schema'])       # 'dev' or 'public'
    """
    return {
        "environment": ENVIRONMENT,
        "schema": SCHEMA,
        "database": {
            "host": CLOUDSQL_CONFIG["host"],
            "port": CLOUDSQL_CONFIG["port"],
            "database": CLOUDSQL_CONFIG["database"],
            "user": CLOUDSQL_CONFIG["user"],
            # Don't expose password
        },
        "gcs": {
            "bucket": GCS_BUCKET,
            "prefix": GCS_TASK_PREFIX,
        },
    }
