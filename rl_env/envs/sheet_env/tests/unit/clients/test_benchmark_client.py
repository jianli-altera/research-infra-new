"""Tests for BenchmarkClient."""

import pytest
import respx
from httpx import Response

from sheet_env_sdk.clients import BenchmarkClient
from sheet_env_sdk.exceptions import NetworkError
from sheet_env_sdk.models import TaskDefinition


@pytest.fixture
def benchmark_client():
    """Create a BenchmarkClient for testing."""
    return BenchmarkClient(
        base_url="https://test-benchmark.example.com",
        bearer_token="test-token",
    )


class TestBenchmarkClient:
    """Tests for BenchmarkClient."""

    def test_get_file_url(self, benchmark_client):
        """Should construct correct file URL."""
        url = benchmark_client.get_file_url("tasks/task1/file.xlsx")
        assert url == "https://test-benchmark.example.com/files/tasks/task1/file.xlsx"

    def test_get_file_url_strips_leading_slash(self, benchmark_client):
        """Should strip leading slash from file path."""
        url = benchmark_client.get_file_url("/tasks/task1/file.xlsx")
        assert url == "https://test-benchmark.example.com/files/tasks/task1/file.xlsx"

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_task_definition_success(self, benchmark_client):
        """Should fetch and parse task definition."""
        respx.get("https://test-benchmark.example.com/tests/Task_1").mock(
            return_value=Response(
                200,
                json={
                    "user_query": "Test query",
                    "initial_file": "/test/file.xlsx",
                    "file_uploads": ["file1.csv", "file2.txt"],
                },
            )
        )

        task = await benchmark_client.get_task_definition("Task_1")

        assert isinstance(task, TaskDefinition)
        assert task.user_query == "Test query"
        assert task.initial_file == "/test/file.xlsx"
        assert task.file_uploads == ["file1.csv", "file2.txt"]

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_task_definition_missing_file_uploads(self, benchmark_client):
        """Should handle missing file_uploads field."""
        respx.get("https://test-benchmark.example.com/tests/Task_1").mock(
            return_value=Response(
                200,
                json={
                    "user_query": "Test query",
                    "initial_file": "test.xlsx",
                    # file_uploads missing
                },
            )
        )

        task = await benchmark_client.get_task_definition("Task_1")

        assert task.file_uploads == []  # Should default to empty list

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_task_definition_not_found(self, benchmark_client):
        """Should raise NetworkError on 404."""
        respx.get("https://test-benchmark.example.com/tests/missing").mock(
            return_value=Response(404, json={"error": "Not found"})
        )

        with pytest.raises(NetworkError, match="404"):
            await benchmark_client.get_task_definition("missing")

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_task_definition_invalid_response(self, benchmark_client):
        """Should raise NetworkError on missing required fields."""
        respx.get("https://test-benchmark.example.com/tests/Task_1").mock(
            return_value=Response(
                200,
                json={
                    "user_query": "Test",
                    # initial_file missing
                },
            )
        )

        with pytest.raises(NetworkError, match="missing field"):
            await benchmark_client.get_task_definition("Task_1")
