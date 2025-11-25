#!/usr/bin/env python3
"""
Pydantic settings configuration for agent generation.
Replaces dotenv-based configuration with type-safe settings.
"""

import getpass
import os
from pathlib import Path
from typing import Optional

from pydantic import Field, validator
from pydantic_settings import BaseSettings


class GenerationSettings(BaseSettings):
    """Settings for agent generation with environment-specific configuration."""

    # Environment configuration
    env: str = Field(
        default_factory=lambda: os.environ.get("ENV", "dev"),
        description="Environment name (dev, prod, etc.)",
    )

    # Application settings
    application_name: str = Field(..., description="Name of the application")
    model_name: str = Field(..., description="Name of the model to serve")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"
        protected_namespaces = ("settings_",)

    @validator("application_name", pre=True)
    def add_user_suffix_for_dev(cls, v, values):
        """Add username suffix to application name in dev environment."""
        env = values.get("env", "dev")
        if env == "dev" and v:
            return f"{v}-{getpass.getuser()}"
        return v


# Convenience functions
def load_settings(env: Optional[str] = None) -> GenerationSettings:
    """
    Load generation settings from environment files.

    Args:
        env: Environment name (e.g., 'dev', 'prod'). If None, uses ENV env var or 'dev'

    Returns:
        Configured GenerationSettings instance
    """
    env_file = get_env_file(env)
    # Create settings with environment files
    return GenerationSettings(_env_file=env_file)


def get_env_file(env: Optional[str] = None) -> Path:
    # Determine environment - prioritize passed parameter, then ENV env var, then default
    if env is None:
        env = os.environ.get("ENV", "dev")

    env_file = Path(__file__).parent / f".env.{env}"
    if not env_file.exists():
        env_file = Path(f"/.env.{env}")

    return env_file


def get_required_setting(setting_name: str, description: Optional[str] = None) -> str:
    """
    Get required setting value or raise error.

    Args:
        setting_name: Name of the setting (will be converted to lowercase)
        description: Optional description for the error message

    Returns:
        Value of the setting

    Raises:
        ValueError: If the setting is not set
    """
    settings = load_settings()

    # Convert setting name to lowercase to match Pydantic field names
    field_name = setting_name.lower()

    try:
        value = getattr(settings, field_name)
        if not value:
            error_msg = f"Missing required setting: {setting_name}"
            if description:
                error_msg += f"\nDescription: {description}"
            error_msg += f"\nPlease set the {setting_name} environment variable or add it to your .env file"
            raise ValueError(error_msg)
        return str(value)
    except AttributeError:
        error_msg = f"Unknown setting: {setting_name}"
        if description:
            error_msg += f"\nDescription: {description}"
        raise ValueError(error_msg)
