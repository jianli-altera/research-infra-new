"""Helper utilities for API client management."""

import os
from contextlib import asynccontextmanager

from ..benchmark_api.client import BenchmarkAPIClient


@asynccontextmanager
async def get_api_client(provided_client: BenchmarkAPIClient | None = None):
    """
    Get or create API client with automatic cleanup.

    If client is provided, uses it without cleanup.
    If client is None, creates new client and cleans up after use.

    Usage:
        async with get_api_client(api_client) as client:
            result = await client.start_benchmark(...)

    Args:
        provided_client: Optional existing client to reuse

    Yields:
        BenchmarkAPIClient instance
    """
    if provided_client is not None:
        # Use provided client, don't close it
        yield provided_client
    else:
        # Create new client and close after use
        api_url = os.getenv(
            "BENCHMARK_API_URL",
            "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run",
        )
        max_concurrent = int(os.getenv("BENCHMARK_MAX_CONCURRENT", "20"))
        timeout = int(os.getenv("BENCHMARK_TIMEOUT", "300"))

        client = BenchmarkAPIClient(
            base_url=api_url,
            max_concurrent=max_concurrent,
            timeout=timeout,
        )

        async with client:
            yield client
