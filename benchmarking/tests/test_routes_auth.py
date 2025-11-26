"""
Unit tests for route authentication with query parameter token support.

Tests the authentication logic for `/files/` and `/export-test/` endpoints:
- Authentication via Authorization header (existing)
- Authentication via query parameter token (new feature)
- Proper error responses for invalid/missing auth

Note: These tests mock the route handlers directly to avoid deep import chains.
The actual route behavior is tested via e2e tests in test_v1_api_e2e.py.
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Optional
from unittest.mock import patch

import pytest
from fastapi import FastAPI, Header, Query
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from jose import jwt

from benchmarking.service.auth import AuthenticationError, require_auth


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


@pytest.fixture
def test_app():
    """Create a test FastAPI app with mock routes that use the same auth pattern."""
    app = FastAPI()

    @app.get("/files/{file_path:path}")
    async def mock_serve_file(
        file_path: str,
        authorization: Optional[str] = Header(None),
        token: Optional[str] = Query(
            None, description="JWT token for browser file access"
        ),
    ):
        """Mock file serving endpoint with same auth pattern as helper_routes."""
        try:
            user = require_auth(authorization, token)
            return {"status": "ok", "user": user["email"], "file": file_path}
        except AuthenticationError as e:
            return JSONResponse(status_code=401, content={"error": str(e)})

    @app.get("/export-test/{task_id}")
    async def mock_export_test(
        task_id: str,
        authorization: Optional[str] = Header(None),
        token: Optional[str] = Query(
            None, description="JWT token for browser file access"
        ),
    ):
        """Mock export endpoint with same auth pattern as test_handler_routes."""
        try:
            user = require_auth(authorization, token)
            return {"status": "ok", "user": user["email"], "task_id": task_id}
        except AuthenticationError as e:
            return JSONResponse(status_code=401, content={"error": str(e)})

    return app


@pytest.fixture
def client(test_app):
    """Create a test client."""
    return TestClient(test_app)


class TestFilesEndpointAuth:
    """Tests for /files/ endpoint authentication pattern."""

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_no_auth_returns_401(self, client):
        """Request without authentication returns 401."""
        response = client.get("/files/test.json")

        assert response.status_code == 401
        assert "error" in response.json()
        assert "Authentication required" in response.json()["error"]

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_invalid_bearer_token_returns_401(self, client):
        """Invalid Bearer token returns 401."""
        response = client.get(
            "/files/test.json",
            headers={"Authorization": "Bearer invalid-token"},
        )

        assert response.status_code == 401
        assert "error" in response.json()

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_valid_bearer_token_returns_200(self, client):
        """Valid Bearer token passes authentication."""
        token = create_test_jwt()
        response = client.get(
            "/files/test.json",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        assert response.json()["user"] == "test@example.com"

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_valid_api_key_returns_200(self, client):
        """Valid API key passes authentication."""
        response = client.get(
            "/files/test.json",
            headers={"Authorization": f"ApiKey {TEST_API_KEY}"},
        )

        assert response.status_code == 200
        assert response.json()["user"] == "api-user"

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_query_param_token_returns_200(self, client):
        """Query parameter token passes authentication."""
        token = create_test_jwt()
        response = client.get(f"/files/test.json?token={token}")

        assert response.status_code == 200
        assert response.json()["user"] == "test@example.com"

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_expired_query_param_token_returns_401(self, client):
        """Expired query parameter token returns 401."""
        expired_token = create_test_jwt(expired=True)
        response = client.get(f"/files/test.json?token={expired_token}")

        assert response.status_code == 401

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_invalid_query_param_token_returns_401(self, client):
        """Invalid query parameter token returns 401."""
        response = client.get("/files/test.json?token=invalid-token")

        assert response.status_code == 401

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_header_takes_priority_over_query_param(self, client):
        """Authorization header is used even when query param is provided."""
        header_token = create_test_jwt(email="header@example.com")
        query_token = create_test_jwt(email="query@example.com")

        response = client.get(
            f"/files/test.json?token={query_token}",
            headers={"Authorization": f"Bearer {header_token}"},
        )

        assert response.status_code == 200
        # Header should take priority
        assert response.json()["user"] == "header@example.com"

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_falls_back_to_query_param_on_invalid_header(self, client):
        """Falls back to query param when header is invalid."""
        query_token = create_test_jwt(email="query@example.com")

        response = client.get(
            f"/files/test.json?token={query_token}",
            headers={"Authorization": "Bearer invalid-token"},
        )

        assert response.status_code == 200
        # Should fall back to query param
        assert response.json()["user"] == "query@example.com"


class TestExportTestEndpointAuth:
    """Tests for /export-test/ endpoint authentication pattern."""

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_no_auth_returns_401(self, client):
        """Request without authentication returns 401."""
        response = client.get("/export-test/task123")

        assert response.status_code == 401
        assert "error" in response.json()

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_valid_bearer_token_returns_200(self, client):
        """Valid Bearer token passes authentication."""
        token = create_test_jwt()
        response = client.get(
            "/export-test/task123",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        assert response.json()["task_id"] == "task123"

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_query_param_token_returns_200(self, client):
        """Query parameter token passes authentication."""
        token = create_test_jwt()
        response = client.get(f"/export-test/task123?token={token}")

        assert response.status_code == 200
        assert response.json()["task_id"] == "task123"
        assert response.json()["user"] == "test@example.com"

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_expired_query_param_token_returns_401(self, client):
        """Expired query parameter token returns 401."""
        expired_token = create_test_jwt(expired=True)
        response = client.get(f"/export-test/task123?token={expired_token}")

        assert response.status_code == 401

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_api_key_returns_200(self, client):
        """API key passes authentication."""
        response = client.get(
            "/export-test/task123",
            headers={"Authorization": f"ApiKey {TEST_API_KEY}"},
        )

        assert response.status_code == 200
        assert response.json()["user"] == "api-user"


class TestUrlEncodedToken:
    """Tests for URL-encoded token handling (for special characters in JWT)."""

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_url_encoded_token_works(self, client):
        """URL-encoded token in query param works correctly."""
        from urllib.parse import quote

        token = create_test_jwt()
        # URL encode the token (simulating what getAuthenticatedUrl does)
        encoded_token = quote(token, safe="")

        response = client.get(f"/files/test.json?token={encoded_token}")

        assert response.status_code == 200
        assert response.json()["user"] == "test@example.com"


class TestMultipleAuthMethods:
    """Tests for scenarios with multiple authentication methods."""

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_api_key_header_with_jwt_query_uses_api_key(self, client):
        """API key header takes priority over JWT query param."""
        jwt_token = create_test_jwt(email="jwt@example.com")

        response = client.get(
            f"/files/test.json?token={jwt_token}",
            headers={"Authorization": f"ApiKey {TEST_API_KEY}"},
        )

        assert response.status_code == 200
        # API key should be used (header takes priority)
        assert response.json()["user"] == "api-user"

    @patch.dict(
        os.environ,
        {"JWT_SECRET_BACKEND_AUTH": TEST_JWT_SECRET, "BENCHMARK_API_KEY": TEST_API_KEY},
    )
    def test_invalid_api_key_falls_back_to_jwt_query(self, client):
        """Invalid API key falls back to JWT query param."""
        jwt_token = create_test_jwt(email="jwt@example.com")

        response = client.get(
            f"/files/test.json?token={jwt_token}",
            headers={"Authorization": "ApiKey invalid-key"},
        )

        assert response.status_code == 200
        # Should fall back to JWT query param
        assert response.json()["user"] == "jwt@example.com"
