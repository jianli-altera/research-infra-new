#!/usr/bin/env python3
"""
Centralized dotenv loading utility.

This module provides a consistent way to load environment variables from .env files
across the entire codebase, with support for environment-specific configurations.
"""

import os
from pathlib import Path
from typing import Optional
import logging

logger = logging.getLogger(__name__)


def load_dotenv_config(
    env: Optional[str] = None,
    base_dir: Optional[Path] = None,
    fallback_to_default: bool = True
) -> Path:
    """
    Load environment variables from .env files with environment-specific support.

    Args:
        env: Environment name (e.g., 'dev', 'prod'). If None, uses ENV env var or 'dev'
        base_dir: Base directory to search for .env files. If None, uses project root
        fallback_to_default: Whether to fallback to .env.dev if env-specific file not found

    Returns:
        Path to the loaded .env file

    Raises:
        FileNotFoundError: If no .env file is found and fallback is disabled
    """
    # Determine environment
    if env is None:
        env = os.environ.get("ENV", "dev")

    # Determine base directory
    if base_dir is None:
        # Find project root by looking for pyproject.toml
        current_dir = Path(__file__).parent
        while current_dir != current_dir.parent:
            if (current_dir / "pyproject.toml").exists():
                base_dir = current_dir
                break
            current_dir = current_dir.parent
        else:
            # Fallback to current working directory
            base_dir = Path.cwd()

    # Try environment-specific file first
    env_file = base_dir / f".env.{env}"

    if env_file.exists():
        _load_dotenv_file(env_file)
        logger.info(f"Loaded environment variables from {env_file}")
        return env_file

    # Fallback to default .env file
    default_file = base_dir / ".env"
    if default_file.exists():
        _load_dotenv_file(default_file)
        logger.info(f"Loaded environment variables from {default_file}")
        return default_file

    # Final fallback to .env.dev if enabled
    if fallback_to_default:
        dev_file = base_dir / ".env.dev"
        if dev_file.exists():
            _load_dotenv_file(dev_file)
            logger.warning(f"Environment-specific .env.{env} not found, loaded {dev_file}")
            return dev_file

    raise FileNotFoundError(
        f"No .env file found in {base_dir}. "
        f"Tried: .env.{env}, .env, .env.dev"
    )


def load_dotenv_simple(base_dir: Optional[Path] = None) -> Optional[Path]:
    """
    Simple dotenv loading that just looks for .env in the base directory.

    Args:
        base_dir: Base directory to search for .env file. If None, uses project root

    Returns:
        Path to the loaded .env file, or None if not found
    """
    if base_dir is None:
        # Find project root by looking for pyproject.toml
        current_dir = Path(__file__).parent
        while current_dir != current_dir.parent:
            if (current_dir / "pyproject.toml").exists():
                base_dir = current_dir
                break
            current_dir = current_dir.parent
        else:
            # Fallback to current working directory
            base_dir = Path.cwd()

    env_file = base_dir / ".env"

    if env_file.exists():
        _load_dotenv_file(env_file)
        logger.info(f"Loaded environment variables from {env_file}")
        return env_file

    logger.warning(f"No .env file found in {base_dir}")
    return None


def _load_dotenv_file(env_file: Path) -> None:
    """Internal function to load dotenv file with error handling."""
    try:
        from dotenv import load_dotenv
        load_dotenv(env_file)
    except ImportError:
        logger.warning("python-dotenv not available, skipping .env file loading")
        raise ImportError(
            "python-dotenv is required but not installed. "
            "Install with: pip install python-dotenv"
        )


def get_required_env(var_name: str, description: Optional[str] = None) -> str:
    """
    Get required environment variable or raise descriptive error.

    Args:
        var_name: Name of the environment variable
        description: Optional description for the error message

    Returns:
        Value of the environment variable

    Raises:
        ValueError: If the environment variable is not set
    """
    value = os.getenv(var_name)
    if not value:
        error_msg = f"Missing required environment variable: {var_name}"
        if description:
            error_msg += f"\nDescription: {description}"
        error_msg += (
            f"\nPlease create a .env file in the project root with:\n"
            f"{var_name}=your_value_here"
        )
        raise ValueError(error_msg)
    return value


def get_env_with_default(var_name: str, default: str, description: Optional[str] = None) -> str:
    """
    Get environment variable with default value.

    Args:
        var_name: Name of the environment variable
        default: Default value if not set
        description: Optional description for logging

    Returns:
        Value of the environment variable or default
    """
    value = os.getenv(var_name, default)
    if description:
        logger.debug(f"{var_name}={value} ({description})")
    return value
