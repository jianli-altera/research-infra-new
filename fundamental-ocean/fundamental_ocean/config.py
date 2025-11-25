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
from typing import Any, Dict

import toml

from fundamental_ocean.env_utils import get_environment as _get_environment
from fundamental_ocean.env_utils import get_schema as _get_schema

# ============================================================================
# ENVIRONMENT DETECTION
# ============================================================================
# Using shared utilities from env_utils to avoid duplication

# Module-level constants computed once at import
ENVIRONMENT = _get_environment()

# ============================================================================
# DATABASE CONFIGURATION
# ============================================================================


# Default CloudSQL configuration
# Read credentials from Modal secret (googlecloud-secret)
def _fetch_modal_secret(key: str, default: str = None) -> str:
    """Fetch a secret from Modal using the fetch_modal_secret.py script.

    Fetches from workspace 'shortcut', environment 'longdev', secret 'googlecloud-secret'.

    Args:
        key: Secret key name (validated to prevent injection)
        default: Default value if secret fetch fails
    """
    import subprocess

    # Validate key to prevent command injection
    # Only allow alphanumeric, underscore, and hyphen characters
    if not key or not all(c.isalnum() or c in ("_", "-") for c in key):
        raise ValueError(f"Invalid secret key format: {key}")

    repo_root = Path(__file__).parent.parent.parent

    # Explicitly pass environment variables to subprocess
    # Ensures MODAL_TOKEN_ID and MODAL_TOKEN_SECRET are available for Modal CLI authentication
    env = os.environ.copy()

    try:
        # Activate shortcut profile (suppress output)
        # Note: This may fail if no profile exists (when using env var auth), which is expected
        subprocess.run(
            ["modal", "profile", "activate", "shortcut"],
            capture_output=True,
            check=False,  # Don't raise on failure - profile may not exist when using env vars
            cwd=repo_root,
            env=env,
        )

        # Run fetch script with properly escaped arguments
        result = subprocess.run(
            [
                "modal",
                "run",
                "--env",
                "longdev",
                "--quiet",
                "scripts/fetch_modal_secret.py",
                "--secret-name",
                "googlecloud-secret",
                "--key",
                key,
            ],
            capture_output=True,
            text=True,
            check=True,
            cwd=repo_root,
            env=env,
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        if default is not None:
            return default
        raise ValueError(
            f"Failed to fetch Modal secret key '{key}' from googlecloud-secret: {e.stderr}"
        )


# Lazy-load DEFAULT_CLOUDSQL_CONFIG to avoid fetching Modal secrets at import time
_DEFAULT_CLOUDSQL_CONFIG = None


def _get_cloudsql_config() -> Dict[str, Any]:
    """Get CloudSQL config from environment variables or Modal secret.

    Reads from environment variables or fetches from Modal secret 'googlecloud-secret'
    (workspace 'shortcut', environment 'longdev').

    Only called if DATABASE_URL is not set and config.toml doesn't exist.
    Results are cached to avoid repeated Modal secret fetches.
    """
    global _DEFAULT_CLOUDSQL_CONFIG
    if _DEFAULT_CLOUDSQL_CONFIG is None:

        def get_config_value(key: str, default: str = None) -> str:
            """Get config value from env or Modal secret."""
            return os.getenv(key) or _fetch_modal_secret(key, default)

        _DEFAULT_CLOUDSQL_CONFIG = {
            "host": get_config_value("POSTGRES_HOST", "localhost"),
            "port": int(get_config_value("POSTGRES_PORT", "5432")),
            "database": get_config_value("POSTGRES_DB", "postgres"),
            "user": get_config_value("POSTGRES_USER", "postgres"),
            "password": get_config_value("POSTGRES_PASSWORD", "postgres"),
        }
    return _DEFAULT_CLOUDSQL_CONFIG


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

# Lazy-load CLOUDSQL_CONFIG to avoid fetching Modal secrets at import time
_CLOUDSQL_CONFIG = None


def _get_full_cloudsql_config() -> Dict[str, Any]:
    """Get full CloudSQL config from TOML or defaults."""
    global _CLOUDSQL_CONFIG
    if _CLOUDSQL_CONFIG is None:
        _cloudsql_section = _config.get("cloudsql", {})
        defaults = _get_cloudsql_config()
        _CLOUDSQL_CONFIG = {
            "host": _cloudsql_section.get("host", defaults["host"]),
            "port": _cloudsql_section.get("port", defaults["port"]),
            "database": _cloudsql_section.get("database", defaults["database"]),
            "user": _cloudsql_section.get("user", defaults["user"]),
            "password": _cloudsql_section.get("password", defaults["password"]),
        }
    return _CLOUDSQL_CONFIG


# Build connection string with schema-specific search_path
# The search_path ensures queries automatically target the correct schema
# Format: schema,public (so extensions in public schema remain accessible)
def _build_connection_string(schema: str | None = None) -> str:
    """Build PostgreSQL connection string with schema routing.

    Args:
        schema: Optional schema name. If None, computes dynamically from ENV.

    Returns:
        PostgreSQL connection URL with schema routing if applicable
    """
    if schema is None:
        # Compute schema dynamically based on current ENV
        schema = _get_schema(_get_environment())

    config = _get_full_cloudsql_config()
    base_url = (
        f"postgresql://{config['user']}:{config['password']}"
        f"@{config['host']}:{config['port']}/{config['database']}"
    )

    # Add search_path parameter for non-public schemas
    if schema != "public":
        # URL-encode the search_path: schema,public
        # %3D is '=', %2C is ','
        search_path = f"{schema},public"
        return f"{base_url}?options=-csearch_path%3D{search_path.replace(',', '%2C')}"

    return base_url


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
    Get database connection URL with dynamic schema routing.

    Computes the schema based on the current ENV variable, ensuring
    test environments query their own schema (dev) rather than production (public).

    Returns:
        Database URL string with appropriate schema routing

    Note:
        Checks DATABASE_URL environment variable first, then tries to construct
        from individual POSTGRES_* environment variables (for Modal secrets),
        then falls back to ~/.ocean/config.toml, then uses built-in defaults.
        Always computes schema dynamically from current ENV variable.
    """
    # Check if DATABASE_URL is set in environment (e.g., in CI)
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        # Use the provided DATABASE_URL as-is (schema routing handled by connection)
        return database_url

    # Check if individual POSTGRES_* environment variables are set (e.g., in Modal)
    # This allows Modal secrets to provide individual components instead of full URL
    postgres_host = os.getenv("POSTGRES_HOST")
    postgres_port = os.getenv("POSTGRES_PORT")
    postgres_db = os.getenv("POSTGRES_DB")
    postgres_user = os.getenv("POSTGRES_USER")
    postgres_password = os.getenv("POSTGRES_PASSWORD")

    if all(
        [postgres_host, postgres_port, postgres_db, postgres_user, postgres_password]
    ):
        # Construct DATABASE_URL from individual components
        schema = _get_schema(_get_environment())
        base_url = (
            f"postgresql://{postgres_user}:{postgres_password}"
            f"@{postgres_host}:{postgres_port}/{postgres_db}"
        )

        # Add search_path parameter for non-public schemas
        if schema != "public":
            # URL-encode the search_path: schema,public
            search_path = f"{schema},public"
            return (
                f"{base_url}?options=-csearch_path%3D{search_path.replace(',', '%2C')}"
            )

        return base_url

    # Otherwise compute from config with schema routing
    return _build_connection_string(schema=None)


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
    Get current database schema dynamically based on ENV.

    Returns:
        'dev' or 'public'
    """
    return _get_schema(_get_environment())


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
    config = _get_full_cloudsql_config()
    return {
        "environment": ENVIRONMENT,
        "schema": get_schema(),
        "database": {
            "host": config["host"],
            "port": config["port"],
            "database": config["database"],
            "user": config["user"],
            # Don't expose password
        },
        "gcs": {
            "bucket": GCS_BUCKET,
            "prefix": GCS_TASK_PREFIX,
        },
    }
