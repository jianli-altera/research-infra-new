"""Unit tests for dual_write helper functions."""

import pytest
from unittest.mock import Mock, patch

pytestmark = pytest.mark.unit


@pytest.mark.asyncio
async def test_write_to_ocean_benchmark_runs_success():
    """Test successful write to ocean_benchmark_runs."""
    from benchmarking.service.helpers.dual_write import write_to_ocean_benchmark_runs

    # Mock Ocean SDK
    mock_ocean = Mock()
    mock_ocean.benchmark_runs.create = Mock(return_value=Mock())  # Non-None return
    mock_ocean.__enter__ = Mock(return_value=mock_ocean)
    mock_ocean.__exit__ = Mock(return_value=False)

    with patch(
        "benchmarking.service.helpers.dual_write.Ocean", return_value=mock_ocean
    ):
        result = await write_to_ocean_benchmark_runs(
            run_id="test_run_123",
            benchmark_type="shortcut",
            task_runs={"task_1": 3, "task_2": 5},
            agent_server_url="https://example.com",
            num_verification_runs=2,
        )

    assert result is True
    assert mock_ocean.benchmark_runs.create.called


@pytest.mark.asyncio
async def test_write_to_ocean_benchmark_runs_duplicate():
    """Test handling of duplicate run_id (create returns None)."""
    from benchmarking.service.helpers.dual_write import write_to_ocean_benchmark_runs

    # Mock Ocean SDK to return None (duplicate)
    mock_ocean = Mock()
    mock_ocean.benchmark_runs.create = Mock(return_value=None)
    mock_ocean.__enter__ = Mock(return_value=mock_ocean)
    mock_ocean.__exit__ = Mock(return_value=False)

    with patch(
        "benchmarking.service.helpers.dual_write.Ocean", return_value=mock_ocean
    ):
        result = await write_to_ocean_benchmark_runs(
            run_id="duplicate_run",
            benchmark_type="shortcut",
            task_runs={"task_1": 1},
            num_verification_runs=1,
        )

    assert result is False
    assert mock_ocean.benchmark_runs.create.called


@pytest.mark.asyncio
async def test_write_to_ocean_benchmark_runs_error():
    """Test error handling - should not raise exception."""
    from benchmarking.service.helpers.dual_write import write_to_ocean_benchmark_runs

    # Mock Ocean SDK to raise exception
    mock_ocean = Mock()
    mock_ocean.benchmark_runs.create = Mock(side_effect=Exception("Database error"))
    mock_ocean.__enter__ = Mock(return_value=mock_ocean)
    mock_ocean.__exit__ = Mock(return_value=False)

    with patch(
        "benchmarking.service.helpers.dual_write.Ocean", return_value=mock_ocean
    ):
        # Should not raise - just log and return False
        result = await write_to_ocean_benchmark_runs(
            run_id="error_run",
            benchmark_type="shortcut",
            task_runs={"task_1": 1},
            num_verification_runs=1,
        )

    assert result is False


@pytest.mark.asyncio
async def test_write_to_ocean_benchmark_runs_converts_format():
    """Test that legacy format is properly converted to Ocean format."""
    from benchmarking.service.helpers.dual_write import write_to_ocean_benchmark_runs

    mock_ocean = Mock()
    captured_benchmark_run = None

    def capture_call(benchmark_run):
        nonlocal captured_benchmark_run
        captured_benchmark_run = benchmark_run
        return Mock()

    mock_ocean.benchmark_runs.create = Mock(side_effect=capture_call)
    mock_ocean.__enter__ = Mock(return_value=mock_ocean)
    mock_ocean.__exit__ = Mock(return_value=False)

    with patch(
        "benchmarking.service.helpers.dual_write.Ocean", return_value=mock_ocean
    ):
        await write_to_ocean_benchmark_runs(
            run_id="test_conversion",
            benchmark_type="longcut",
            task_runs={"task_1": 3, "task_2": 5},
            agent_server_url="https://server.com",
            api_url="https://api.com",
            agent_commit_id="abc123",
            description="Test run",
            metadata={"key": "value"},
            num_verification_runs=2,
        )

    # Verify conversion
    assert captured_benchmark_run is not None
    assert captured_benchmark_run.benchmark_run_id == "test_conversion"
    assert captured_benchmark_run.agent_server_url == "https://server.com"
    assert captured_benchmark_run.api_url == "https://api.com"
    assert captured_benchmark_run.agent_commit_id == "abc123"
    assert captured_benchmark_run.description == "Test run"
    assert captured_benchmark_run.metadata == {"key": "value"}

    # Verify task_runs converted to TaskRun objects
    assert "task_1" in captured_benchmark_run.task_runs
    assert "task_2" in captured_benchmark_run.task_runs
    task_run_1 = captured_benchmark_run.task_runs["task_1"]
    assert task_run_1.task_id == "task_1"
    assert task_run_1.task_repeat_count == 3
    assert len(task_run_1.verifier_repeat_counts_per_task_repeat) == 1
