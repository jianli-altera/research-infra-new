"""
Unit tests for authentication module.

Tests:
- extract_user_from_jwt: JWT token extraction and validation
- validate_api_key: API key validation
- extract_user_from_auth_header: Authorization header parsing
- require_auth: Combined auth with header and query param token support
"""

import os
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from jose import jwt

from benchmarking.service.auth import (
    AuthenticationError,
    extract_user_from_auth_header,
    extract_user_from_jwt,
    require_auth,
    validate_api_key,
)


# Test constants
TEST_JWT_SECRET = "test-jwt-secret-key-12345"
TEST_API_KEY = "test-api-key-abc123"


def create_test_jwt(
    sub: str = "user123",
    email: str = "test@example.com",
    name: str = "Test User",
    audience: str = "longcut-backend",
    expired: bool = False,
) -> str:
    """Create a test JWT token with specified claims."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "email": email,
        "name": name,
        "aud": audience,
        "iat": now,
        "exp": now + timedelta(hours=-1 if expired else 1),
    }
    return jwt.encode(payload, TEST_JWT_SECRET, algorithm="HS256")


class TestExtractUserFromJwt:
    """Tests for extract_user_from_jwt function."""

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_valid_jwt_returns_user_info(self):
        """Valid JWT returns user information."""
        token = create_test_jwt()
        result = extract_user_from_jwt(token)

        assert result is not None
        assert result["sub"] == "user123"
        assert result["email"] == "test@example.com"
        assert result["name"] == "Test User"

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_expired_jwt_returns_none(self):
        """Expired JWT returns None."""
        token = create_test_jwt(expired=True)
        result = extract_user_from_jwt(token)

        assert result is None

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_invalid_audience_returns_none(self):
        """JWT with wrong audience returns None."""
        token = create_test_jwt(audience="wrong-audience")
        result = extract_user_from_jwt(token)

        assert result is None

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": "wrong-secret"})
    def test_invalid_signature_returns_none(self):
        """JWT with invalid signature returns None."""
        # Token signed with TEST_JWT_SECRET but validated with different secret
        token = create_test_jwt()
        result = extract_user_from_jwt(token)

        assert result is None

    @patch.dict(os.environ, {}, clear=True)
    def test_missing_jwt_secret_returns_none(self):
        """Missing JWT secret returns None."""
        token = create_test_jwt()
        result = extract_user_from_jwt(token)

        assert result is None

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_malformed_jwt_returns_none(self):
        """Malformed JWT returns None."""
        result = extract_user_from_jwt("not-a-valid-jwt")

        assert result is None


class TestValidateApiKey:
    """Tests for validate_api_key function."""

    @patch.dict(os.environ, {"BENCHMARK_API_KEY": TEST_API_KEY})
    def test_valid_api_key_returns_true(self):
        """Valid API key returns True."""
        assert validate_api_key(TEST_API_KEY) is True

    @patch.dict(os.environ, {"BENCHMARK_API_KEY": TEST_API_KEY})
    def test_invalid_api_key_returns_false(self):
        """Invalid API key returns False."""
        assert validate_api_key("wrong-api-key") is False

    @patch.dict(os.environ, {}, clear=True)
    def test_missing_api_key_env_returns_false(self):
        """Missing BENCHMARK_API_KEY env var returns False."""
        assert validate_api_key("any-key") is False


class TestExtractUserFromAuthHeader:
    """Tests for extract_user_from_auth_header function."""

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_bearer_jwt_extracts_user(self):
        """Bearer token with valid JWT extracts user info."""
        token = create_test_jwt()
        result = extract_user_from_auth_header(f"Bearer {token}")

        assert result is not None
        assert result["email"] == "test@example.com"
        assert result["auth_method"] == "jwt"

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_bearer_lowercase_works(self):
        """Lowercase 'bearer' prefix works."""
        token = create_test_jwt()
        result = extract_user_from_auth_header(f"bearer {token}")

        assert result is not None
        assert result["auth_method"] == "jwt"

    @patch.dict(os.environ, {"BENCHMARK_API_KEY": TEST_API_KEY})
    def test_apikey_extracts_user(self):
        """ApiKey header extracts API user info."""
        result = extract_user_from_auth_header(f"ApiKey {TEST_API_KEY}")

        assert result is not None
        assert result["email"] == "api-user"
        assert result["name"] == "API User"
        assert result["auth_method"] == "api_key"

    @patch.dict(os.environ, {"BENCHMARK_API_KEY": TEST_API_KEY})
    def test_apikey_lowercase_works(self):
        """Lowercase 'apikey' prefix works."""
        result = extract_user_from_auth_header(f"apikey {TEST_API_KEY}")

        assert result is not None
        assert result["auth_method"] == "api_key"

    def test_none_header_returns_none(self):
        """None authorization header returns None."""
        result = extract_user_from_auth_header(None)

        assert result is None

    def test_empty_header_returns_none(self):
        """Empty authorization header returns None."""
        result = extract_user_from_auth_header("")

        assert result is None

    def test_unknown_format_returns_none(self):
        """Unknown authorization format returns None."""
        result = extract_user_from_auth_header("Basic dXNlcjpwYXNz")

        assert result is None

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_bearer_empty_token_returns_none(self):
        """Bearer with empty token returns None."""
        result = extract_user_from_auth_header("Bearer ")

        assert result is None


class TestRequireAuth:
    """Tests for require_auth function."""

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_valid_authorization_header_returns_user(self):
        """Valid Authorization header returns user info."""
        token = create_test_jwt()
        result = require_auth(f"Bearer {token}")

        assert result is not None
        assert result["email"] == "test@example.com"
        assert result["auth_method"] == "jwt"

    @patch.dict(os.environ, {"BENCHMARK_API_KEY": TEST_API_KEY})
    def test_valid_api_key_returns_user(self):
        """Valid API key returns user info."""
        result = require_auth(f"ApiKey {TEST_API_KEY}")

        assert result is not None
        assert result["auth_method"] == "api_key"

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_query_param_token_works(self):
        """Query parameter token works when header is missing."""
        token = create_test_jwt()
        result = require_auth(None, token=token)

        assert result is not None
        assert result["email"] == "test@example.com"
        assert result["auth_method"] == "jwt_query"

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_header_takes_priority_over_query_param(self):
        """Authorization header is used even when query param is provided."""
        header_token = create_test_jwt(email="header@example.com")
        query_token = create_test_jwt(email="query@example.com")

        result = require_auth(f"Bearer {header_token}", token=query_token)

        assert result is not None
        assert result["email"] == "header@example.com"
        assert result["auth_method"] == "jwt"

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_falls_back_to_query_param_on_invalid_header(self):
        """Falls back to query param when header is invalid."""
        query_token = create_test_jwt(email="query@example.com")

        result = require_auth("Bearer invalid-token", token=query_token)

        assert result is not None
        assert result["email"] == "query@example.com"
        assert result["auth_method"] == "jwt_query"

    def test_no_auth_raises_error(self):
        """Missing authentication raises AuthenticationError."""
        with pytest.raises(AuthenticationError) as exc_info:
            require_auth(None)

        assert "Authentication required" in str(exc_info.value)

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_invalid_header_and_no_query_raises_error(self):
        """Invalid header with no query param raises AuthenticationError."""
        with pytest.raises(AuthenticationError):
            require_auth("Bearer invalid-token")

    @patch.dict(os.environ, {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET})
    def test_expired_token_in_query_raises_error(self):
        """Expired token in query param raises AuthenticationError."""
        expired_token = create_test_jwt(expired=True)

        with pytest.raises(AuthenticationError):
            require_auth(None, token=expired_token)
