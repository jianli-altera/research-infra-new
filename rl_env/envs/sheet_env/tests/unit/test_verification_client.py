"""Tests for VerificationClient."""

import io
from pathlib import Path

import pytest
import respx
from httpx import Response

from sheet_env_sdk.clients import VerificationClient
from sheet_env_sdk.exceptions import VerificationError


@pytest.fixture
def verification_client():
    """Create a VerificationClient for testing."""
    return VerificationClient(
        base_url="https://test-verification.example.com",
        bearer_token="test-token",
    )


class TestVerificationClient:
    """Tests for VerificationClient."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_verify_with_bytes_success(self, verification_client):
        """Should verify bytes and return results."""
        respx.post("https://test-verification.example.com/learning/verify-with-file").mock(
            return_value=Response(
                200,
                json={
                    "score": 0.95,
                    "verification_type": "exact_match",
                    "success": True,
                    "error": None,
                },
            )
        )

        file_bytes = b"test file content"
        result = await verification_client.verify_with_bytes(
            task_id="Task_1",
            file_bytes=file_bytes,
        )

        assert result.score == 0.95
        assert result.success is True
        assert result.verification_type == "exact_match"

    @pytest.mark.asyncio
    @respx.mock
    async def test_verify_with_bytes_with_benchmark_id(self, verification_client):
        """Should include benchmark_id in request."""
        route = respx.post(
            "https://test-verification.example.com/learning/verify-with-file"
        ).mock(
            return_value=Response(
                200,
                json={
                    "score": 1.0,
                    "verification_type": "exact",
                    "success": True,
                },
            )
        )

        await verification_client.verify_with_bytes(
            task_id="Task_1",
            file_bytes=b"content",
            benchmark_id="benchmark-123",
        )

        # Verify benchmark_id was sent
        assert route.called
        call = route.calls.last
        assert b"benchmark_id" in call.request.content
        assert b"benchmark-123" in call.request.content

    @pytest.mark.asyncio
    @respx.mock
    async def test_verify_with_bytes_failure(self, verification_client):
        """Should handle verification failure."""
        respx.post("https://test-verification.example.com/learning/verify-with-file").mock(
            return_value=Response(
                200,
                json={
                    "score": 0.0,
                    "verification_type": "exact_match",
                    "success": False,
                    "error": "Files do not match",
                },
            )
        )

        result = await verification_client.verify_with_bytes(
            task_id="Task_1",
            file_bytes=b"wrong content",
        )

        assert result.success is False
        assert result.score == 0.0
        assert "do not match" in result.error

    @pytest.mark.asyncio
    @respx.mock
    async def test_verify_with_bytes_api_error(self, verification_client):
        """Should raise VerificationError on API failure."""
        respx.post("https://test-verification.example.com/learning/verify-with-file").mock(
            return_value=Response(500, json={"error": "Internal error"})
        )

        with pytest.raises(VerificationError, match="Failed to verify"):
            await verification_client.verify_with_bytes(
                task_id="Task_1",
                file_bytes=b"content",
            )

    @pytest.mark.asyncio
    @respx.mock
    async def test_verify_with_file_success(self, verification_client, tmp_path):
        """Should read file and verify it."""
        respx.post("https://test-verification.example.com/learning/verify-with-file").mock(
            return_value=Response(
                200,
                json={
                    "score": 0.90,
                    "verification_type": "fuzzy_match",
                    "success": True,
                },
            )
        )

        # Create temp file
        test_file = tmp_path / "test.xlsx"
        test_file.write_bytes(b"test content")

        result = await verification_client.verify_with_file(
            task_id="Task_1",
            file_path=test_file,
        )

        assert result.score == 0.90
        assert result.success is True

    @pytest.mark.asyncio
    async def test_verify_with_file_not_found(self, verification_client):
        """Should raise FileNotFoundError for missing file."""
        with pytest.raises(FileNotFoundError):
            await verification_client.verify_with_file(
                task_id="Task_1",
                file_path="/nonexistent/file.xlsx",
            )

    @pytest.mark.asyncio
    @respx.mock
    async def test_verify_with_summarize_flag(self, verification_client):
        """Should send summarize parameter."""
        route = respx.post(
            "https://test-verification.example.com/learning/verify-with-file"
        ).mock(
            return_value=Response(
                200,
                json={"score": 1.0, "verification_type": "exact", "success": True},
            )
        )

        await verification_client.verify_with_bytes(
            task_id="Task_1",
            file_bytes=b"content",
            summarize=True,
        )

        # Verify summarize=true was sent
        assert route.called
        call = route.calls.last
        assert b"summarize" in call.request.content
        assert b"true" in call.request.content
