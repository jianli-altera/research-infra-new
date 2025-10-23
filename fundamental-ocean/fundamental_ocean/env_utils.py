"""
Shared environment detection utilities.

This module provides a single source of truth for environment detection
to avoid duplication across alembic/env.py and config.py.
"""

import os


def get_environment() -> str:
    """
    Determine current environment from ENV variable.

    Supported values: 'dev' or 'prod'
    Default: 'dev' (safe by default - explicit prod opt-in)

    Returns:
        'dev' or 'prod'

    Examples:
        ENV not set -> 'dev'
        ENV=dev -> 'dev'
        ENV=prod -> 'prod'
        ENV=anything_else -> 'dev' (safe default)
    """
    env_value = os.getenv("ENV", "dev").lower()
    # Only support dev and prod
    return "prod" if env_value == "prod" else "dev"


def get_schema(environment: str = None) -> str:
    """
    Map environment to PostgreSQL schema.

    Args:
        environment: 'dev' or 'prod' (if None, calls get_environment())

    Returns:
        'dev' or 'public'

    Examples:
        get_schema('dev') -> 'dev'
        get_schema('prod') -> 'public'
        get_schema() -> 'dev' or 'public' (based on ENV)
    """
    if environment is None:
        environment = get_environment()

    return "public" if environment == "prod" else "dev"
