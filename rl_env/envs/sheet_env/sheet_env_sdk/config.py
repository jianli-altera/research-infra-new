"""Configuration management using pydantic-settings."""

from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict

from sheet_env_sdk import constants


class Config(BaseSettings):
    """SDK configuration with automatic environment variable loading.

    Configuration values can be provided via environment variables (SHEET_ENV_* prefix),
    .env file, or constructor arguments.
    """

    # Service URLs
    session_url: HttpUrl = Field(
        default=constants.DEFAULT_SESSION_URL,
        description="Session service base URL",
    )

    agent_url: HttpUrl = Field(
        default=constants.DEFAULT_AGENT_URL,
        description="Agent service base URL",
    )

    benchmark_url: HttpUrl = Field(
        default=constants.DEFAULT_BENCHMARK_URL,
        description="Benchmark service base URL",
    )

    verification_url: HttpUrl = Field(
        default=constants.DEFAULT_VERIFICATION_URL,
        description="Verification service base URL",
    )

    api_url: HttpUrl = Field(
        default=constants.DEFAULT_API_URL,
        description="Spreadsheet API URL (frontend)",
    )

    # Authentication
    bearer_token: str = Field(
        default=constants.DEFAULT_BEARER_TOKEN,
        description="Authentication bearer token",
        min_length=1,
    )

    # Timeouts and limits
    default_timeout: float = Field(
        default=constants.DEFAULT_TIMEOUT,
        ge=constants.MIN_TIMEOUT,
        le=constants.MAX_TIMEOUT,
        description="Default request timeout in seconds",
    )

    session_timeout: float = Field(
        default=constants.SESSION_TIMEOUT,
        ge=constants.MIN_SESSION_TIMEOUT,
        le=constants.MAX_SESSION_TIMEOUT,
        description="Session creation timeout in seconds (includes browser startup)",
    )

    max_connections: int = Field(
        default=constants.DEFAULT_MAX_CONNECTIONS,
        ge=constants.MIN_CONNECTIONS,
        le=constants.MAX_CONNECTIONS,
        description="Maximum number of concurrent HTTP connections",
    )

    # Retry configuration
    max_retries: int = Field(
        default=constants.DEFAULT_MAX_RETRIES,
        ge=constants.MIN_RETRIES,
        le=constants.MAX_RETRIES,
        description="Maximum number of retry attempts for transient errors",
    )

    retry_min_wait: float = Field(
        default=constants.DEFAULT_RETRY_MIN_WAIT,
        ge=constants.MIN_RETRY_WAIT,
        le=constants.RETRY_MIN_WAIT_UPPER_BOUND,
        description="Minimum wait time between retries in seconds",
    )

    retry_max_wait: float = Field(
        default=constants.DEFAULT_RETRY_MAX_WAIT,
        ge=constants.RETRY_MAX_WAIT_LOWER_BOUND,
        le=constants.RETRY_MAX_WAIT_UPPER_BOUND,
        description="Maximum wait time between retries in seconds",
    )

    # Session defaults
    default_spreadsheet_type: str = Field(
        default=constants.DEFAULT_SPREADSHEET_TYPE,
        description="Default spreadsheet type (spreadjs or excel)",
    )

    use_proxy: bool = Field(
        default=constants.DEFAULT_USE_PROXY,
        description="Use session_api proxy URLs for agent communication",
    )

    # Sandbox infrastructure configuration
    sandbox_timeout: int = Field(
        default=constants.DEFAULT_SANDBOX_TIMEOUT,
        ge=60,  # At least 1 minute
        le=24 * 60 * 60,  # At most 24 hours
        description="Sandbox lifetime in seconds (how long the sandbox stays alive)",
    )

    sandbox_cpu: int = Field(
        default=constants.DEFAULT_SANDBOX_CPU,
        ge=1,
        le=16,
        description="CPU cores for sandbox",
    )

    sandbox_memory: int = Field(
        default=constants.DEFAULT_SANDBOX_MEMORY,
        ge=512,
        le=32768,
        description="Memory in MB for sandbox",
    )

    model_config = SettingsConfigDict(
        env_prefix=constants.ENV_PREFIX,
        env_file=constants.ENV_FILE,
        env_file_encoding=constants.ENV_FILE_ENCODING,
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
            "connect": min(constants.DEFAULT_CONNECT_TIMEOUT, self.default_timeout),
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
