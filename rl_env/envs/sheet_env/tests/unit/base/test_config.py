"""Tests for configuration management."""

import pytest
from pydantic import ValidationError

from sheet_env_sdk.config import Config


def test_config_with_defaults():
    """Config should have sensible defaults."""
    config = Config(bearer_token="test-token")

    assert config.bearer_token == "test-token"
    assert config.default_timeout == 60.0
    assert config.max_connections == 10
    assert config.max_retries == 3


def test_config_validates_bearer_token():
    """Config should validate bearer_token is not empty."""
    with pytest.raises(ValidationError, match="bearer_token"):
        Config(bearer_token="")


def test_config_validates_urls():
    """Config should validate URL formats."""
    with pytest.raises(ValidationError):
        Config(
            bearer_token="test",
            session_url="not-a-valid-url"
        )


def test_config_validates_timeout_range():
    """Config should validate timeout is within reasonable range."""
    with pytest.raises(ValidationError):
        Config(
            bearer_token="test",
            default_timeout=0.5  # Too low (minimum is 1.0)
        )

    with pytest.raises(ValidationError):
        Config(
            bearer_token="test",
            default_timeout=700.0  # Too high (maximum is 600.0)
        )


def test_config_validates_max_connections():
    """Config should validate max_connections range."""
    with pytest.raises(ValidationError):
        Config(
            bearer_token="test",
            max_connections=0  # Too low
        )

    with pytest.raises(ValidationError):
        Config(
            bearer_token="test",
            max_connections=200  # Too high
        )


def test_config_get_timeout_config():
    """Config should return httpx-compatible timeout config."""
    config = Config(bearer_token="test", default_timeout=30.0)
    timeout_config = config.get_timeout_config()

    assert timeout_config["timeout"] == 30.0
    assert timeout_config["connect"] == 10.0  # min(10, 30)


def test_config_get_limits_config():
    """Config should return httpx-compatible limits config."""
    config = Config(bearer_token="test", max_connections=20)
    limits_config = config.get_limits_config()

    assert limits_config["max_keepalive_connections"] == 20
    assert limits_config["max_connections"] == 20


def test_config_from_env_vars(monkeypatch):
    """Config should load from environment variables."""
    monkeypatch.setenv("SHEET_ENV_BEARER_TOKEN", "env-token")
    monkeypatch.setenv("SHEET_ENV_DEFAULT_TIMEOUT", "45.0")
    monkeypatch.setenv("SHEET_ENV_MAX_RETRIES", "5")

    config = Config()

    assert config.bearer_token == "env-token"
    assert config.default_timeout == 45.0
    assert config.max_retries == 5


def test_config_constructor_overrides_env(monkeypatch):
    """Constructor arguments should override environment variables."""
    monkeypatch.setenv("SHEET_ENV_BEARER_TOKEN", "env-token")

    config = Config(bearer_token="constructor-token")

    assert config.bearer_token == "constructor-token"


def test_config_retry_settings():
    """Config should have sensible retry settings."""
    config = Config(bearer_token="test")

    assert config.max_retries == 3
    assert config.retry_min_wait == 2.0
    assert config.retry_max_wait == 10.0


def test_config_custom_retry_settings():
    """Config should allow custom retry settings."""
    config = Config(
        bearer_token="test",
        max_retries=5,
        retry_min_wait=1.0,
        retry_max_wait=20.0,
    )

    assert config.max_retries == 5
    assert config.retry_min_wait == 1.0
    assert config.retry_max_wait == 20.0
