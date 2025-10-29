"""
Tests for file upload error handling improvements.

Testing Strategy:
- Unit tests: Test error classification logic in isolation
- Integration tests: Test retry behavior with mocked dependencies
- Contract tests: Verify error propagation through API layers

We avoid over-mocking by testing at the right abstraction level.
"""

import sys
from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest

from multicut.webenv.server.browser_utils import (
    FileDownloadError,
    _download_file_from_url,
    file_upload,
)

# Mock agent_proxy module before any imports that depend on it
# Create a proper mock router that FastAPI can include
mock_agent_router = Mock()
mock_agent_router.routes = []
mock_agent_router.on_startup = []
mock_agent_router.on_shutdown = []
mock_agent_router.redirect_slashes = True
mock_agent_router.default = None
sys.modules["multicut.agent_proxy"] = Mock()
sys.modules["multicut.agent_proxy.agent_routes"] = Mock(agent_router=mock_agent_router)


# ============================================================================
# Unit Tests: Error Classification Logic
# ============================================================================


class TestErrorClassification:
    """Test the core logic: how _download_file_from_url classifies HTTP errors."""

    @pytest.mark.parametrize("status_code", [400, 401, 403, 404, 429])
    @pytest.mark.asyncio
    async def test_4xx_errors_raise_file_download_error(self, status_code):
        """4xx client errors should raise FileDownloadError (non-retriable)."""
        url = f"https://example.com/file{status_code}.xlsx"

        # Minimal mock: just the HTTP response
        mock_response = Mock()
        mock_response.status_code = status_code
        mock_response.reason_phrase = "Client Error"

        error = httpx.HTTPStatusError(
            f"{status_code} Error",
            request=Mock(url=url),
            response=mock_response,
        )

        with patch(
            "multicut.webenv.server.browser_utils.httpx.AsyncClient"
        ) as mock_client:
            mock_client.return_value.__aenter__.return_value.get.side_effect = error

            with pytest.raises(FileDownloadError) as exc_info:
                await _download_file_from_url(url)

            # Verify the error was properly classified
            assert exc_info.value.status_code == status_code
            assert exc_info.value.url == url
            assert str(status_code) in str(exc_info.value)

    @pytest.mark.parametrize("status_code", [500, 502, 503, 504])
    @pytest.mark.asyncio
    async def test_5xx_errors_are_not_classified_as_file_download_error(
        self, status_code
    ):
        """5xx server errors should raise HTTPStatusError (retriable)."""
        url = "https://example.com/server-error.xlsx"

        mock_response = Mock()
        mock_response.status_code = status_code
        mock_response.reason_phrase = "Server Error"

        error = httpx.HTTPStatusError(
            f"{status_code} Error",
            request=Mock(url=url),
            response=mock_response,
        )

        with patch(
            "multicut.webenv.server.browser_utils.httpx.AsyncClient"
        ) as mock_client:
            mock_client.return_value.__aenter__.return_value.get.side_effect = error

            # Should raise original error, NOT FileDownloadError
            with pytest.raises(httpx.HTTPStatusError) as exc_info:
                await _download_file_from_url(url)

            assert exc_info.value.response.status_code == status_code

    @pytest.mark.asyncio
    async def test_successful_download_returns_temp_file(self):
        """Successful download should return a temp file path."""
        url = "https://example.com/valid.xlsx"
        content = b"test content"

        mock_response = Mock()
        mock_response.content = content
        mock_response.raise_for_status = Mock()

        with patch(
            "multicut.webenv.server.browser_utils.httpx.AsyncClient"
        ) as mock_client:
            mock_client.return_value.__aenter__.return_value.get.return_value = (
                mock_response
            )

            result = await _download_file_from_url(url)

            assert result.endswith(".xlsx")
            # Verify file extension is preserved from URL


# ============================================================================
# Integration Tests: Retry Behavior
# ============================================================================


class TestRetryBehavior:
    """Test that the @page_retry decorator properly handles different error types."""

    @pytest.mark.asyncio
    async def test_file_upload_does_not_retry_file_download_error(self):
        """FileDownloadError should fail immediately without retries."""
        url = "https://example.com/missing.xlsx"

        with patch(
            "multicut.webenv.server.browser_utils._download_file_from_url"
        ) as mock_download:
            mock_download.side_effect = FileDownloadError(
                "File not accessible", status_code=404, url=url
            )

            with pytest.raises(FileDownloadError):
                await file_upload(Mock(), url)

            # Critical: Should only attempt once (no retries)
            assert mock_download.call_count == 1

    @pytest.mark.asyncio
    async def test_file_upload_retries_http_status_error(self):
        """HTTPStatusError (5xx) should trigger retries."""
        url = "https://example.com/flaky.xlsx"

        with patch(
            "multicut.webenv.server.browser_utils._download_file_from_url"
        ) as mock_download:
            mock_response = Mock(status_code=503)
            error = httpx.HTTPStatusError(
                "503 Error", request=Mock(), response=mock_response
            )
            mock_download.side_effect = error

            with pytest.raises(httpx.HTTPStatusError):
                await file_upload(Mock(), url)

            # Should retry 3 times (decorator config)
            assert mock_download.call_count == 3

    @pytest.mark.asyncio
    async def test_file_upload_retries_network_errors(self):
        """Network errors should trigger retries."""
        url = "https://example.com/network-issue.xlsx"

        with patch(
            "multicut.webenv.server.browser_utils._download_file_from_url"
        ) as mock_download:
            mock_download.side_effect = httpx.ConnectError("Connection failed")

            with pytest.raises(httpx.ConnectError):
                await file_upload(Mock(), url)

            # Should retry 3 times
            assert mock_download.call_count == 3


# ============================================================================
# Contract Tests: API Error Propagation
# ============================================================================


class TestSessionAPIErrorContract:
    """
    Test that session_api correctly maps sandbox errors to HTTP status codes.

    These are "contract tests" - we verify the API contract without testing
    the full implementation details.
    """

    @pytest.mark.asyncio
    async def test_400_from_sandbox_returns_400_to_client(self):
        """When sandbox returns 400 (bad file URL), API should return 400."""
        from fastapi import HTTPException

        from multicut.webenv.server.session_api import (
            SessionCreateRequest,
            create_session,
        )

        with (
            patch(
                "multicut.webenv.server.session_api._create_vm_internal",
                new_callable=AsyncMock,
            ) as mock_vm,
            patch(
                "multicut.webenv.server.session_api.http_client", new_callable=AsyncMock
            ) as mock_http,
            patch("multicut.webenv.server.session_api.sessions") as mock_sessions,
        ):
            mock_vm.return_value = {
                "vm_id": "test",
                "tunnel_url": "https://test.com",
                "port": 8000,
                "is_healthy": True,
            }
            mock_sessions.contains.aio = AsyncMock(return_value=False)
            mock_sessions.put.aio = AsyncMock()

            # Sandbox returns 400
            mock_response = Mock(status_code=400, text="Invalid file URL")
            mock_http.post.side_effect = httpx.HTTPStatusError(
                "400", request=Mock(), response=mock_response
            )

            request = SessionCreateRequest(
                session_id="test", api_url="https://api.example.com"
            )

            with pytest.raises(HTTPException) as exc_info:
                await create_session(request)

            # Contract: 400 from sandbox -> 400 to client
            assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_500_from_sandbox_returns_502_to_client(self):
        """When sandbox returns 500, API should return 502 (Bad Gateway)."""
        from fastapi import HTTPException

        from multicut.webenv.server.session_api import (
            SessionCreateRequest,
            create_session,
        )

        with (
            patch(
                "multicut.webenv.server.session_api._create_vm_internal",
                new_callable=AsyncMock,
            ) as mock_vm,
            patch(
                "multicut.webenv.server.session_api.http_client", new_callable=AsyncMock
            ) as mock_http,
            patch("multicut.webenv.server.session_api.sessions") as mock_sessions,
        ):
            mock_vm.return_value = {
                "vm_id": "test",
                "tunnel_url": "https://test.com",
                "port": 8000,
                "is_healthy": True,
            }
            mock_sessions.contains.aio = AsyncMock(return_value=False)
            mock_sessions.put.aio = AsyncMock()

            # Sandbox returns 500
            mock_response = Mock(status_code=500, text="Internal error")
            mock_http.post.side_effect = httpx.HTTPStatusError(
                "500", request=Mock(), response=mock_response
            )

            request = SessionCreateRequest(
                session_id="test", api_url="https://api.example.com"
            )

            with pytest.raises(HTTPException) as exc_info:
                await create_session(request)

            # Contract: 500 from sandbox -> 502 to client (upstream error)
            assert exc_info.value.status_code == 502

    @pytest.mark.asyncio
    async def test_timeout_returns_504_to_client(self):
        """When sandbox times out, API should return 504 (Gateway Timeout)."""
        from fastapi import HTTPException

        from multicut.webenv.server.session_api import (
            SessionCreateRequest,
            create_session,
        )

        with (
            patch(
                "multicut.webenv.server.session_api._create_vm_internal",
                new_callable=AsyncMock,
            ) as mock_vm,
            patch(
                "multicut.webenv.server.session_api.http_client", new_callable=AsyncMock
            ) as mock_http,
            patch("multicut.webenv.server.session_api.sessions") as mock_sessions,
        ):
            mock_vm.return_value = {
                "vm_id": "test",
                "tunnel_url": "https://test.com",
                "port": 8000,
                "is_healthy": True,
            }
            mock_sessions.contains.aio = AsyncMock(return_value=False)
            mock_sessions.put.aio = AsyncMock()

            mock_http.post.side_effect = httpx.TimeoutException("Timeout")

            request = SessionCreateRequest(
                session_id="test", api_url="https://api.example.com"
            )

            with pytest.raises(HTTPException) as exc_info:
                await create_session(request)

            # Contract: Timeout -> 504 to client
            assert exc_info.value.status_code == 504


class TestSpreadJSErrorContract:
    """Test that spreadjs_env_app properly handles FileDownloadError."""

    @pytest.mark.asyncio
    async def test_file_download_error_returns_400(self):
        """When file download fails with 404, should return 400 to client."""
        from fastapi import HTTPException

        from multicut.webenv.server.spreadjs_env_app import (
            StartSessionRequest,
            start_session,
        )

        with (
            patch("multicut.webenv.server.spreadjs_env_app.browser") as mock_browser,
            patch("multicut.webenv.server.spreadjs_env_app.sessions", {}),
            patch(
                "multicut.webenv.server.spreadjs_env_app.build_browser_context",
                new_callable=AsyncMock,
            ) as mock_build_ctx,
            patch(
                "multicut.webenv.server.spreadjs_env_app._setup_authentication",
                new_callable=AsyncMock,
            ),
            patch(
                "multicut.webenv.server.spreadjs_env_app.wait_for_loading",
                new_callable=AsyncMock,
            ),
            patch(
                "multicut.webenv.server.spreadjs_env_app.asyncio.sleep",
                new_callable=AsyncMock,
            ),
            patch(
                "multicut.webenv.server.spreadjs_env_app.file_upload",
                new_callable=AsyncMock,
            ) as mock_upload,
            patch(
                "multicut.webenv.server.spreadjs_env_app.handle_error_and_cleanup",
                new_callable=AsyncMock,
            ) as mock_cleanup,
            patch("multicut.webenv.server.spreadjs_env_app.Path") as mock_path_cls,
        ):
            # Mock browser connection
            mock_browser.is_connected.return_value = True

            # Mock context and page creation
            mock_context = AsyncMock()
            mock_page = AsyncMock()
            mock_browser.new_context = AsyncMock(return_value=mock_context)
            mock_context.new_page = AsyncMock(return_value=mock_page)
            mock_context.set_extra_http_headers = AsyncMock()

            # Mock page methods
            mock_page.goto = AsyncMock()
            mock_page.wait_for_selector = AsyncMock()

            # Mock Path.mkdir
            mock_path_instance = Mock()
            mock_path_instance.mkdir = Mock()
            mock_path_cls.return_value = mock_path_instance

            # Mock async helper functions
            mock_build_ctx.return_value = {}
            mock_cleanup.return_value = {}

            # File download fails with 404
            mock_upload.side_effect = FileDownloadError(
                "File not accessible",
                status_code=404,
                url="https://example.com/missing.xlsx",
            )

            request = StartSessionRequest(
                session_id="test",
                init_file_url="https://example.com/missing.xlsx",
                api_url="https://api.example.com",
            )

            with pytest.raises(HTTPException) as exc_info:
                await start_session(request)

            # Contract: FileDownloadError -> 400 to client
            assert exc_info.value.status_code == 400
            assert "Invalid file URL" in str(exc_info.value.detail)

    @pytest.mark.asyncio
    async def test_generic_error_returns_500(self):
        """Generic errors should return 500."""
        from fastapi import HTTPException

        from multicut.webenv.server.spreadjs_env_app import (
            StartSessionRequest,
            start_session,
        )

        with (
            patch("multicut.webenv.server.spreadjs_env_app.browser") as mock_browser,
            patch("multicut.webenv.server.spreadjs_env_app.sessions", {}),
            patch(
                "multicut.webenv.server.spreadjs_env_app.build_browser_context",
                new_callable=AsyncMock,
            ) as mock_build_ctx,
            patch(
                "multicut.webenv.server.spreadjs_env_app.handle_error_and_cleanup",
                new_callable=AsyncMock,
            ) as mock_cleanup,
            patch("multicut.webenv.server.spreadjs_env_app.Path") as mock_path_cls,
        ):
            mock_browser.is_connected.return_value = True
            mock_browser.new_context = AsyncMock(
                side_effect=RuntimeError("Unexpected error")
            )

            # Mock Path.mkdir
            mock_path_instance = Mock()
            mock_path_instance.mkdir = Mock()
            mock_path_cls.return_value = mock_path_instance

            # build_browser_context is async and returns a dict
            mock_build_ctx.return_value = {}

            # handle_error_and_cleanup is async and returns diagnostic paths
            mock_cleanup.return_value = {}

            request = StartSessionRequest(
                session_id="test", init_file_url="", api_url="https://api.example.com"
            )

            with pytest.raises(HTTPException) as exc_info:
                await start_session(request)

            # Contract: Generic error -> 500 to client
            assert exc_info.value.status_code == 500
