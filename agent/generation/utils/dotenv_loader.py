#!/usr/bin/env python3
"""
Simple dotenv loading utility for agent generation.
"""

import getpass
import os
from pathlib import Path
from typing import Optional


def load_dotenv_config(env: Optional[str] = None) -> None:
    """
    Load environment variables from .env files with environment-specific support.

    Args:
        env: Environment name (e.g., 'dev', 'prod'). If None, uses ENV env var or 'dev'
    """
    if env is None:
        env = os.environ.get("ENV", "dev")

    env_file = Path(__file__).parent / f".env.{env}"

    # Look for .env files - check utils directory first (local), then root (Modal)
    if not env_file.exists():
        # Look in root directory for Modal deployment
        env_file = Path(f"/.env.{env}")

    # Try environment-specific file first, then fallback to .env.dev
    if env_file.exists():
        from dotenv import load_dotenv
        load_dotenv(env_file)


def get_required_env(var_name: str, description: Optional[str] = None) -> str:
    """
    Get required environment variable or raise error.

    Args:
        var_name: Name of the environment variable
        description: Optional description for the error message

    Returns:
        Value of the environment variable

    Raises:
        ValueError: If the environment variable is not set
    """
    env = os.environ.get("ENV", "dev")
    value = os.getenv(var_name)
    if not value:
        error_msg = f"Missing required environment variable: {var_name}"
        if description:
            error_msg += f"\nDescription: {description}"
        error_msg += f"\nPlease create a .env file in the project root with:\n{var_name}=your_value_here"
        raise ValueError(error_msg)
    if var_name == "APPLICATION_NAME" and env == "dev":
        value += "-" + getpass.getuser()
    return value
