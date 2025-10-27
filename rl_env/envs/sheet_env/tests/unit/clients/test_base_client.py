"""Tests for BaseHTTPClient."""

import httpx
import pytest
import respx
from httpx import Response

from sheet_env_sdk.clients.base import BaseHTTPClient
from sheet_env_sdk.exceptions import NetworkError


@pytest.fixture
def base_client():
    """Create a BaseHTTPClient for testing."""
    return BaseHTTPClient(
        base_url="https://test-api.example.com",
        bearer_token="test-token",
        max_retries=3,
        retry_min_wait=0.1,
        retry_max_wait=0.5,
    )


class TestBaseHTTPClient:
    """Tests for BaseHTTPClient."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_success(self, base_client):
        """Should make GET request successfully."""
        respx.get("https://test-api.example.com/endpoint").mock(
            return_value=Response(200, json={"data": "value"})
        )

        response = await base_client._get("endpoint")

        assert response.status_code == 200
        assert response.json()["data"] == "value"

    @pytest.mark.asyncio
    @respx.mock
    async def test_post_success(self, base_client):
        """Should make POST request successfully."""
        respx.post("https://test-api.example.com/endpoint").mock(
            return_value=Response(201, json={"created": True})
        )

        response = await base_client._post("endpoint", json={"key": "value"})

        assert response.status_code == 201
        assert response.json()["created"] is True

    @pytest.mark.asyncio
    @respx.mock
    async def test_delete_success(self, base_client):
        """Should make DELETE request successfully."""
        respx.delete("https://test-api.example.com/endpoint").mock(
            return_value=Response(204)
        )

        response = await base_client._delete("endpoint")

        assert response.status_code == 204

    @pytest.mark.asyncio
    @respx.mock
    async def test_put_success(self, base_client):
        """Should make PUT request successfully."""
        respx.put("https://test-api.example.com/endpoint").mock(
            return_value=Response(200, json={"updated": True})
        )

        response = await base_client._put("endpoint", json={"key": "new_value"})

        assert response.status_code == 200

    @pytest.mark.asyncio
    @respx.mock
    async def test_request_strips_leading_slash(self, base_client):
        """Should handle endpoints with leading slash."""
        route = respx.get("https://test-api.example.com/endpoint").mock(
            return_value=Response(200)
        )

        await base_client._get("/endpoint")

        assert route.called

    @pytest.mark.asyncio
    @respx.mock
    async def test_retry_on_timeout(self, base_client):
        """Should retry on timeout errors."""
        route = respx.get("https://test-api.example.com/endpoint").mock(
            side_effect=[
                httpx.TimeoutException("Timeout 1"),
                httpx.TimeoutException("Timeout 2"),
                Response(200, json={"success": True}),
            ]
        )

        response = await base_client._get("endpoint")

        assert response.status_code == 200
        assert route.call_count == 3  # 2 failures + 1 success

    @pytest.mark.asyncio
    @respx.mock
    async def test_retry_on_connection_error(self, base_client):
        """Should retry on connection errors."""
        route = respx.get("https://test-api.example.com/endpoint").mock(
            side_effect=[
                httpx.ConnectError("Connection failed"),
                Response(200, json={"success": True}),
            ]
        )

        response = await base_client._get("endpoint")

        assert response.status_code == 200
        assert route.call_count == 2

    @pytest.mark.asyncio
    @respx.mock
    async def test_max_retries_exhausted(self, base_client):
        """Should raise NetworkError after max retries."""
        respx.get("https://test-api.example.com/endpoint").mock(
            side_effect=httpx.TimeoutException("Always timeout")
        )

        with pytest.raises(NetworkError, match="failed after 3 retries"):
            await base_client._get("endpoint")

    @pytest.mark.asyncio
    @respx.mock
    async def test_no_retry_on_4xx_errors(self, base_client):
        """Should not retry on 4xx errors."""
        route = respx.get("https://test-api.example.com/endpoint").mock(
            return_value=Response(404, json={"error": "Not found"})
        )

        with pytest.raises(NetworkError, match="404"):
            await base_client._get("endpoint")

        # Should only be called once (no retry)
        assert route.call_count == 1

    @pytest.mark.asyncio
    @respx.mock
    async def test_no_retry_on_5xx_errors(self, base_client):
        """Should not retry on 5xx errors."""
        route = respx.get("https://test-api.example.com/endpoint").mock(
            return_value=Response(500, json={"error": "Server error"})
        )

        with pytest.raises(NetworkError, match="500"):
            await base_client._get("endpoint")

        # Should only be called once (no retry)
        assert route.call_count == 1

    @pytest.mark.asyncio
    @respx.mock
    async def test_bearer_token_included(self, base_client):
        """Should include bearer token in requests."""
        route = respx.get("https://test-api.example.com/endpoint").mock(
            return_value=Response(200)
        )

        await base_client._get("endpoint")

        assert route.called
        call = route.calls.last
        assert "Authorization" in call.request.headers
        assert call.request.headers["Authorization"] == "Bearer test-token"

    @pytest.mark.asyncio
    async def test_context_manager(self):
        """Should work as async context manager."""
        async with BaseHTTPClient("https://test.com", "token") as client:
            assert client.base_url == "https://test.com"
        # Client should be closed after exiting context

    @pytest.mark.asyncio
    async def test_close(self, base_client):
        """Should close HTTP client."""
        await base_client.close()
        # After closing, client should not be usable

    def test_strips_trailing_slash_from_base_url(self):
        """Should strip trailing slash from base URL."""
        client = BaseHTTPClient(
            base_url="https://test.com/",
            bearer_token="token"
        )
        assert client.base_url == "https://test.com"
