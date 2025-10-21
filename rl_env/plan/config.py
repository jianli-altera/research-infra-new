"""
Centralized configuration for rl_env.

This module provides a single source of truth for all configuration,
replacing hardcoded URLs and credentials scattered throughout the codebase.

Usage:
    from rl_env.config import settings

    # Automatically uses correct environment
    print(settings.session_url)  # https://production--multicut-server.modal.run

Environment Variables:
    RL_ENV_ENVIRONMENT: dev | staging | production (default: dev)
    RL_ENV_MODAL_TOKEN_ID: Modal authentication token ID (required)
    RL_ENV_MODAL_TOKEN_SECRET: Modal authentication secret (required)
    RL_ENV_BEARER_TOKEN: API bearer token (required)

    # Optional overrides for custom deployments
    RL_ENV_SESSION_URL: Override session service URL
    RL_ENV_AGENT_URL: Override agent proxy URL
    RL_ENV_BENCHMARK_URL: Override benchmark service URL
    RL_ENV_VERIFICATION_URL: Override verification service URL

Example:
    # .env file
    RL_ENV_ENVIRONMENT=production
    RL_ENV_MODAL_TOKEN_ID=ak-xxxxx
    RL_ENV_MODAL_TOKEN_SECRET=as-xxxxx
    RL_ENV_BEARER_TOKEN=secure-token-here

    # In code
    from rl_env.config import settings

    async def create_session():
        response = await httpx.post(
            f"{settings.session_url}/sessions",
            headers={"Authorization": f"Bearer {settings.bearer_token}"}
        )
"""

import os
from enum import Enum
from typing import Optional

from pydantic import Field, field_validator, ConfigDict
from pydantic_settings import BaseSettings


class Environment(str, Enum):
    """Deployment environment."""

    DEV = "dev"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """
    Application settings with validation.

    All settings can be overridden via environment variables with
    RL_ENV_ prefix (case-insensitive).
    """

    model_config = ConfigDict(
        env_file=".env",
        env_prefix="RL_ENV_",
        case_sensitive=False,
        extra="ignore",  # Ignore extra env vars
    )

    # Environment
    environment: Environment = Field(
        default=Environment.DEV,
        description="Deployment environment (dev/staging/production)"
    )

    # Secrets (REQUIRED - will raise error if not set)
    modal_token_id: str = Field(
        ...,  # Required field
        description="Modal authentication token ID",
        min_length=10
    )

    modal_token_secret: str = Field(
        ...,  # Required field
        description="Modal authentication secret",
        min_length=10
    )

    bearer_token: str = Field(
        ...,  # Required field
        description="API bearer token for authentication",
        min_length=10
    )

    # Service URLs (auto-generated from environment, or explicitly set)
    session_url: Optional[str] = Field(
        default=None,
        description="Session manager service URL (auto-generated if not set)"
    )

    agent_url: Optional[str] = Field(
        default=None,
        description="Agent proxy service URL (auto-generated if not set)"
    )

    benchmark_url: Optional[str] = Field(
        default=None,
        description="Benchmark service URL (auto-generated if not set)"
    )

    verification_url: Optional[str] = Field(
        default=None,
        description="Verification service URL (auto-generated if not set)"
    )

    # Timeouts and limits
    default_timeout_seconds: int = Field(
        default=30,
        description="Default HTTP timeout in seconds",
        ge=1,
        le=600
    )

    setup_timeout_seconds: int = Field(
        default=120,
        description="Session setup timeout in seconds",
        ge=10,
        le=600
    )

    execute_timeout_seconds: int = Field(
        default=300,
        description="Code execution timeout in seconds",
        ge=10,
        le=600
    )

    max_retries: int = Field(
        default=3,
        description="Maximum number of retry attempts for transient errors",
        ge=0,
        le=10
    )

    # Sandbox configuration (for orchestrator_env)
    sandbox_cpu: float = Field(
        default=1.0,
        description="CPU cores per sandbox",
        ge=0.25,
        le=8.0
    )

    sandbox_memory: int = Field(
        default=10240,
        description="Memory per sandbox in MB",
        ge=512,
        le=32768
    )

    sandbox_timeout: int = Field(
        default=3600,
        description="Sandbox timeout in seconds",
        ge=60,
        le=7200
    )

    # Feature flags
    enable_checkpointing: bool = Field(
        default=True,
        description="Enable checkpoint saving (disable for performance testing)"
    )

    enable_metrics: bool = Field(
        default=True,
        description="Enable metrics collection"
    )

    enable_tracing: bool = Field(
        default=True,
        description="Enable distributed tracing"
    )

    @field_validator("bearer_token")
    @classmethod
    def validate_bearer_token(cls, v: str) -> str:
        """Ensure bearer token is not the old default."""
        if v == "iloveshortcutai":
            raise ValueError(
                "Default bearer token detected. "
                "Please set RL_ENV_BEARER_TOKEN to a secure value."
            )
        return v

    @field_validator("modal_token_id")
    @classmethod
    def validate_modal_token_id(cls, v: str) -> str:
        """Ensure Modal token ID is not the old compromised value."""
        if v == "ak-rJ414SKb9r9iK2MFOftT8P":
            raise ValueError(
                "Compromised Modal token detected. "
                "Please rotate credentials and set RL_ENV_MODAL_TOKEN_ID."
            )
        return v

    def get_session_url(self) -> str:
        """
        Get session manager URL.

        If explicitly set via RL_ENV_SESSION_URL, use that.
        Otherwise, auto-generate from environment.

        Returns:
            Full URL to session manager service

        Example:
            >>> settings.environment = Environment.PRODUCTION
            >>> settings.get_session_url()
            'https://production--multicut-server-multicut-server.modal.run'
        """
        if self.session_url:
            return self.session_url

        return f"https://{self.environment.value}--multicut-server-multicut-server.modal.run"

    def get_agent_url(self) -> str:
        """
        Get agent proxy URL.

        Returns:
            Full URL to agent proxy service (including /agents path)
        """
        if self.agent_url:
            return self.agent_url

        return f"https://{self.environment.value}--agent-proxy-agent-proxy-api.modal.run/agents"

    def get_benchmark_url(self) -> str:
        """
        Get benchmark service URL.

        Returns:
            Full URL to benchmark service
        """
        if self.benchmark_url:
            return self.benchmark_url

        # Note: benchmark service uses different naming convention
        env_prefix = "shortcut-longdev" if self.environment == Environment.DEV else self.environment.value
        return f"https://{env_prefix}--benchmark-service-benchmark-api.modal.run"

    def get_verification_url(self) -> str:
        """
        Get verification service URL.

        Returns:
            Full URL to verification service
        """
        if self.verification_url:
            return self.verification_url

        env_prefix = "shortcut-longdev" if self.environment == Environment.DEV else self.environment.value
        return f"https://{env_prefix}--verification-api-verification-api.modal.run"

    def validate_all(self) -> None:
        """
        Validate all configuration on startup.

        Raises:
            ValueError: If any configuration is invalid

        Example:
            >>> settings = Settings()
            >>> settings.validate_all()  # Raises if invalid
        """
        # Check environment-specific restrictions
        if self.environment == Environment.PRODUCTION:
            # Production must not use dev/staging URLs
            for url in [self.session_url, self.agent_url, self.benchmark_url, self.verification_url]:
                if url and ("training" in url or "staging" in url or "dev" in url):
                    raise ValueError(
                        f"Production environment cannot use non-production URL: {url}"
                    )

        # Log configuration (without secrets)
        import logging
        logger = logging.getLogger(__name__)
        logger.info(
            "Configuration loaded",
            environment=self.environment.value,
            session_url=self.get_session_url(),
            agent_url=self.get_agent_url(),
            checkpointing_enabled=self.enable_checkpointing,
            metrics_enabled=self.enable_metrics,
        )


# Global singleton
try:
    settings = Settings()
    settings.validate_all()
except Exception as e:
    # Provide helpful error message
    import sys
    print(f"❌ Configuration Error: {e}", file=sys.stderr)
    print("\nRequired environment variables:", file=sys.stderr)
    print("  RL_ENV_MODAL_TOKEN_ID", file=sys.stderr)
    print("  RL_ENV_MODAL_TOKEN_SECRET", file=sys.stderr)
    print("  RL_ENV_BEARER_TOKEN", file=sys.stderr)
    print("\nOptional:", file=sys.stderr)
    print("  RL_ENV_ENVIRONMENT=dev|staging|production (default: dev)", file=sys.stderr)
    print("\nCreate a .env file or set environment variables.", file=sys.stderr)
    raise


# Convenience exports
__all__ = ["settings", "Settings", "Environment"]
