"""Configuration management using pydantic-settings."""

from typing import Optional
from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    """SDK configuration with automatic environment variable loading.

    Configuration values can be provided via environment variables (SHEET_ENV_* prefix),
    .env file, or constructor arguments.
    """

    # Service URLs
    session_url: HttpUrl = Field(
        default="https://fairies-dev--spreadsheet-session-api-session-api.modal.run",
        description="Session service base URL",
    )

    agent_url: HttpUrl = Field(
        default="https://fairies-training2--agent-proxy-agent-proxy-api.modal.run/agents",
        description="Agent service base URL",
    )

    benchmark_url: HttpUrl = Field(
        default="https://shortcut-longdev--benchmark-service-benchmark-api.modal.run",
        description="Benchmark service base URL",
    )

    verification_url: HttpUrl = Field(
        default="https://shortcut-longdev--verification-api-verification-api.modal.run",
        description="Verification service base URL",
    )

    api_url: HttpUrl = Field(
        default="https://pr-sc-2442.shortcut.ai",
        description="Spreadsheet API URL (frontend)",
    )

    # Authentication
    bearer_token: str = Field(
        default="iloveshortcutai",
        description="Authentication bearer token",
        min_length=1,
    )

    # Timeouts and limits
    default_timeout: float = Field(
        default=60.0,
        ge=1.0,
        le=600.0,
        description="Default request timeout in seconds",
    )

    session_timeout: float = Field(
        default=180.0,
        ge=30.0,
        le=600.0,
        description="Session creation timeout in seconds (includes browser startup)",
    )

    max_connections: int = Field(
        default=10,
        ge=1,
        le=100,
        description="Maximum number of concurrent HTTP connections",
    )

    # Retry configuration
    max_retries: int = Field(
        default=3,
        ge=0,
        le=10,
        description="Maximum number of retry attempts for transient errors",
    )

    retry_min_wait: float = Field(
        default=2.0,
        ge=0.1,
        le=30.0,
        description="Minimum wait time between retries in seconds",
    )

    retry_max_wait: float = Field(
        default=10.0,
        ge=1.0,
        le=60.0,
        description="Maximum wait time between retries in seconds",
    )

    # Session defaults
    default_spreadsheet_type: str = Field(
        default="spreadjs",
        description="Default spreadsheet type (spreadjs or excel)",
    )

    use_proxy: bool = Field(
        default=True,
        description="Use session_api proxy URLs for agent communication",
    )

    model_config = SettingsConfigDict(
        env_prefix="SHEET_ENV_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",  # Ignore extra fields
    )

    def get_timeout_config(self) -> dict:
        """Get httpx-compatible timeout configuration.

        Returns:
            dict: Timeout configuration for httpx.Timeout
        """
        return {
            "timeout": self.default_timeout,
            "connect": min(10.0, self.default_timeout),
        }

    def get_limits_config(self) -> dict:
        """Get httpx-compatible connection limits.

        Returns:
            dict: Limits configuration for httpx.Limits
        """
        return {
            "max_keepalive_connections": self.max_connections,
            "max_connections": self.max_connections,
        }
