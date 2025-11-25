"""Base HTTP client with connection pooling and retry logic."""

import logging
from typing import Any, Dict, Optional

import httpx
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from sheet_env_sdk import constants
from sheet_env_sdk.exceptions import NetworkError

logger = logging.getLogger(__name__)


class BaseHTTPClient:
    """Base HTTP client with automatic retry and connection pooling.

    Features:
    - Automatic retry with exponential backoff for transient errors
    - Connection pooling for better performance
    - Proper timeout configuration
    - Context manager support for resource cleanup

    Args:
        base_url: Base URL for the service
        bearer_token: Authentication bearer token
        timeout: Request timeout in seconds
        max_connections: Maximum number of concurrent connections
        max_retries: Maximum number of retry attempts
        retry_min_wait: Minimum wait time between retries
        retry_max_wait: Maximum wait time between retries
    """

    def __init__(
        self,
        base_url: str,
        bearer_token: str,
        timeout: float = constants.DEFAULT_TIMEOUT,
        max_connections: int = constants.DEFAULT_MAX_CONNECTIONS,
        max_retries: int = constants.DEFAULT_MAX_RETRIES,
        retry_min_wait: float = constants.DEFAULT_RETRY_MIN_WAIT,
        retry_max_wait: float = constants.DEFAULT_RETRY_MAX_WAIT,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_min_wait = retry_min_wait
        self.retry_max_wait = retry_max_wait

        # Setup headers
        self.headers = {"Authorization": f"Bearer {bearer_token}"}

        # Configure connection pooling
        limits = httpx.Limits(
            max_keepalive_connections=max_connections,
            max_connections=max_connections,
        )

        # Create async client
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout, connect=min(constants.DEFAULT_CONNECT_TIMEOUT, timeout)),
            headers=self.headers,
            limits=limits,
            follow_redirects=True,
        )

    async def close(self):
        """Close the HTTP client and release connections."""
        await self.client.aclose()

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()

    def _make_retry_decorator(self):
        """Create retry decorator with current configuration."""
        return retry(
            stop=stop_after_attempt(self.max_retries),
            wait=wait_exponential(
                multiplier=constants.RETRY_MULTIPLIER,
                min=self.retry_min_wait,
                max=self.retry_max_wait,
            ),
            retry=retry_if_exception_type(
                (
                    httpx.TimeoutException,
                    httpx.ConnectError,
                    httpx.ReadTimeout,
                )
            ),
            reraise=True,
        )

    async def _request(
        self,
        method: str,
        endpoint: str,
        raise_for_status: bool = True,
        **kwargs: Any,
    ) -> httpx.Response:
        """Make HTTP request with automatic retry.

        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint (relative to base_url)
            raise_for_status: Whether to raise exception on HTTP errors
            **kwargs: Additional arguments passed to httpx

        Returns:
            httpx.Response object

        Raises:
            NetworkError: On HTTP errors or connection failures
        """
        url = f"{self.base_url}/{endpoint.lstrip('/')}"

        # Create retry decorator and apply it to the request function
        retry_decorator = self._make_retry_decorator()

        @retry_decorator
        async def _do_request():
            try:
                logger.debug(f"{method} {url}")
                response = await self.client.request(method, url, **kwargs)

                if raise_for_status:
                    response.raise_for_status()

                return response

            except httpx.HTTPStatusError as e:
                # HTTP error (4xx, 5xx)
                logger.error(
                    f"{method} {endpoint} failed: {e.response.status_code} - {e.response.text[: constants.LOG_CHAR_LIMIT]}"
                )
                raise NetworkError(
                    f"{method} {endpoint} failed with status {e.response.status_code}: "
                    f"{e.response.text[: constants.LOG_CHAR_LIMIT]}"
                ) from e

            except (httpx.TimeoutException, httpx.ReadTimeout) as e:
                # Timeout (will be retried)
                logger.warning(f"{method} {endpoint} timed out, retrying...")
                raise

            except httpx.ConnectError as e:
                # Connection error (will be retried)
                logger.warning(f"{method} {endpoint} connection error, retrying...")
                raise

            except Exception as e:
                # Other errors (not retried)
                logger.error(f"{method} {endpoint} failed with unexpected error: {e}")
                raise NetworkError(f"{method} {endpoint} failed: {str(e)}") from e

        try:
            return await _do_request()
        except (httpx.TimeoutException, httpx.ConnectError, httpx.ReadTimeout) as e:
            # Retry exhausted
            raise NetworkError(
                f"{method} {endpoint} failed after {self.max_retries} retries: {str(e)}"
            ) from e

    async def _get(self, endpoint: str, **kwargs: Any) -> httpx.Response:
        """Make GET request.

        Args:
            endpoint: API endpoint
            **kwargs: Additional arguments passed to httpx

        Returns:
            httpx.Response object
        """
        return await self._request("GET", endpoint, **kwargs)

    async def _post(self, endpoint: str, **kwargs: Any) -> httpx.Response:
        """Make POST request.

        Args:
            endpoint: API endpoint
            **kwargs: Additional arguments passed to httpx

        Returns:
            httpx.Response object
        """
        return await self._request("POST", endpoint, **kwargs)

    async def _delete(self, endpoint: str, **kwargs: Any) -> httpx.Response:
        """Make DELETE request.

        Args:
            endpoint: API endpoint
            **kwargs: Additional arguments passed to httpx

        Returns:
            httpx.Response object
        """
        return await self._request("DELETE", endpoint, **kwargs)

    async def _put(self, endpoint: str, **kwargs: Any) -> httpx.Response:
        """Make PUT request.

        Args:
            endpoint: API endpoint
            **kwargs: Additional arguments passed to httpx

        Returns:
            httpx.Response object
        """
        return await self._request("PUT", endpoint, **kwargs)
