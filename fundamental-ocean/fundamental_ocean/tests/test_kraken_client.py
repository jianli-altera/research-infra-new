"""Tests for kraken_client module."""

import pytest
from unittest.mock import Mock, patch, MagicMock
from fundamental_ocean.analyze.kraken_client import (
    KrakenAgentClient,
    REGENERATE_ANALYSES,
)
from fundamental_ocean.analyze.constants import KRAKEN_ERROR_PREFIX


class TestKrakenAgentClient:
    """Test KrakenAgentClient class."""

    def test_init_default_values(self):
        """Test initialization with default values."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url") as mock_url:
            mock_url.return_value = "https://test.modal.run"

            client = KrakenAgentClient()

            assert client.model_name == "claude-sonnet-4-5-20250929"
            assert client.endpoint_url == "https://test.modal.run"
            assert client._ocean is None
            assert client.console is None

    def test_init_custom_values(self):
        """Test initialization with custom values."""
        mock_console = Mock()
        client = KrakenAgentClient(
            model_name="custom-model",
            endpoint_url="https://custom.url",
            console=mock_console,
        )

        assert client.model_name == "custom-model"
        assert client.endpoint_url == "https://custom.url"
        assert client.console == mock_console

    def test_ocean_property_lazy_loading(self):
        """Test Ocean instance is created lazily."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch(
                "fundamental_ocean.analyze.kraken_client.Ocean"
            ) as mock_ocean_class:
                mock_ocean = Mock()
                mock_ocean_class.return_value = mock_ocean

                client = KrakenAgentClient()
                assert client._ocean is None

                # Access ocean property
                ocean = client.ocean

                assert ocean == mock_ocean
                mock_ocean_class.assert_called_once()
                # Second access should return same instance
                ocean2 = client.ocean
                assert ocean2 == mock_ocean
                assert mock_ocean_class.call_count == 1

    def test_close_method(self):
        """Test close method closes Ocean connection."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch(
                "fundamental_ocean.analyze.kraken_client.Ocean"
            ) as mock_ocean_class:
                mock_ocean = Mock()
                mock_ocean_class.return_value = mock_ocean

                client = KrakenAgentClient()
                # Trigger lazy loading
                _ = client.ocean

                client.close()

                mock_ocean.close.assert_called_once()
                assert client._ocean is None

    def test_close_when_ocean_not_initialized(self):
        """Test close method when Ocean hasn't been initialized."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            client = KrakenAgentClient()
            # Should not raise error
            client.close()
            assert client._ocean is None

    def test_context_manager(self):
        """Test client as context manager."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch(
                "fundamental_ocean.analyze.kraken_client.Ocean"
            ) as mock_ocean_class:
                mock_ocean = Mock()
                mock_ocean_class.return_value = mock_ocean

                with KrakenAgentClient() as client:
                    _ = client.ocean  # Trigger lazy loading
                    assert client._ocean is not None

                # Should be closed after exiting context
                mock_ocean.close.assert_called_once()

    def test_log_with_console(self):
        """Test _log method with console."""
        mock_console = Mock()
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            client = KrakenAgentClient(console=mock_console)

            client._log("Test message", "info")

            mock_console.print.assert_called_once()
            assert "[blue]Test message[/blue]" in str(mock_console.print.call_args)

    def test_log_without_console(self):
        """Test _log method without console."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch("builtins.print") as mock_print:
                client = KrakenAgentClient()

                client._log("Test message", "warning")

                mock_print.assert_called_once_with("Test message")

    def test_get_trace_ids_success(self):
        """Test _get_trace_ids retrieves trace IDs successfully."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch(
                "fundamental_ocean.analyze.kraken_client.Ocean"
            ) as mock_ocean_class:
                mock_ocean = Mock()
                mock_execution1 = Mock()
                mock_execution1.id = "trace_1"
                mock_execution2 = Mock()
                mock_execution2.id = "trace_2"
                mock_ocean.executions.query.return_value = [
                    mock_execution1,
                    mock_execution2,
                ]
                mock_ocean_class.return_value = mock_ocean

                client = KrakenAgentClient()
                trace_ids = client._get_trace_ids("benchmark_123", "task_456")

                assert trace_ids == ["trace_1", "trace_2"]
                mock_ocean.executions.query.assert_called_once_with(
                    benchmark_run_id="benchmark_123", task_id="task_456"
                )

    def test_get_trace_ids_no_executions(self):
        """Test _get_trace_ids when no executions found."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch(
                "fundamental_ocean.analyze.kraken_client.Ocean"
            ) as mock_ocean_class:
                mock_ocean = Mock()
                mock_ocean.executions.query.return_value = []
                mock_ocean_class.return_value = mock_ocean

                client = KrakenAgentClient()
                trace_ids = client._get_trace_ids("benchmark_123")

                assert trace_ids == []

    def test_get_trace_ids_exception(self):
        """Test _get_trace_ids handles exceptions."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch(
                "fundamental_ocean.analyze.kraken_client.Ocean"
            ) as mock_ocean_class:
                mock_ocean = Mock()
                mock_ocean.executions.query.side_effect = Exception("Database error")
                mock_ocean_class.return_value = mock_ocean

                client = KrakenAgentClient()
                trace_ids = client._get_trace_ids("benchmark_123")

                assert trace_ids == []

    def test_call_llm_for_analysis_missing_api_key(self):
        """Test _call_llm_for_analysis when API key is missing."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch("os.getenv", return_value=None):
                client = KrakenAgentClient()

                result = client._call_llm_for_analysis("Test prompt")

                assert KRAKEN_ERROR_PREFIX in result
                assert "ANTHROPIC_API_KEY" in result

    def test_call_llm_for_analysis_with_caching(self):
        """Test _call_llm_for_analysis with prompt caching enabled."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch("os.getenv", return_value="test-key"):
                with patch("anthropic.Anthropic") as mock_anthropic:
                    mock_client = Mock()
                    mock_response = Mock()
                    mock_response.content = [Mock(text="LLM response")]
                    mock_client.messages.create.return_value = mock_response
                    mock_anthropic.return_value = mock_client

                    client = KrakenAgentClient()
                    result = client._call_llm_for_analysis(
                        "Test prompt", use_caching=True
                    )

                    assert result == "LLM response"
                    # Verify cache control was passed
                    call_args = mock_client.messages.create.call_args
                    messages = call_args[1]["messages"]
                    assert isinstance(messages[0]["content"], list)
                    assert messages[0]["content"][0]["cache_control"] == {
                        "type": "ephemeral"
                    }

    def test_call_llm_for_analysis_without_caching(self):
        """Test _call_llm_for_analysis with caching disabled."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch("os.getenv", return_value="test-key"):
                with patch("anthropic.Anthropic") as mock_anthropic:
                    mock_client = Mock()
                    mock_response = Mock()
                    mock_response.content = [Mock(text="LLM response")]
                    mock_client.messages.create.return_value = mock_response
                    mock_anthropic.return_value = mock_client

                    client = KrakenAgentClient()
                    result = client._call_llm_for_analysis(
                        "Test prompt", use_caching=False
                    )

                    assert result == "LLM response"
                    # Verify prompt was passed as string
                    call_args = mock_client.messages.create.call_args
                    messages = call_args[1]["messages"]
                    assert messages[0]["content"] == "Test prompt"

    def test_analyze_single_trace_success(self):
        """Test _analyze_single_trace with successful response."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch(
                "fundamental_ocean.analyze.kraken_client.requests.post"
            ) as mock_post:
                mock_response = Mock()
                mock_response.json.return_value = {
                    "success": True,
                    "result": "Analysis complete",
                    "error": None,
                }
                mock_post.return_value = mock_response

                client = KrakenAgentClient()
                result = client._analyze_single_trace("trace_123")

                assert result == "Analysis complete"

    def test_analyze_single_trace_error_response(self):
        """Test _analyze_single_trace with error response."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch(
                "fundamental_ocean.analyze.kraken_client.requests.post"
            ) as mock_post:
                mock_response = Mock()
                mock_response.json.return_value = {
                    "success": False,
                    "result": "",
                    "error": f"{KRAKEN_ERROR_PREFIX} Analysis failed",
                }
                mock_post.return_value = mock_response

                client = KrakenAgentClient()
                result = client._analyze_single_trace("trace_123")

                assert KRAKEN_ERROR_PREFIX in result
                assert "Analysis failed" in result

    def test_analyze_single_trace_exception(self):
        """Test _analyze_single_trace handles exceptions."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch(
                "fundamental_ocean.analyze.kraken_client.requests.post"
            ) as mock_post:
                mock_post.side_effect = Exception("Network error")

                client = KrakenAgentClient()
                result = client._analyze_single_trace("trace_123")

                assert KRAKEN_ERROR_PREFIX in result
                assert "Network error" in result

    def test_trace_process_success(self):
        """Test trace_process method."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch(
                "fundamental_ocean.analyze.kraken_client.Ocean"
            ) as mock_ocean_class:
                mock_ocean = Mock()
                mock_execution = Mock()
                mock_execution.benchmark_run_id = "bench_123"
                mock_execution.task_id = "task_456"
                mock_ocean.executions.get.return_value = mock_execution
                mock_ocean_class.return_value = mock_ocean

                client = KrakenAgentClient()

                with patch.object(
                    client, "_process", return_value="Analysis result"
                ) as mock_process:
                    result = client.trace_process("trace_789")

                    assert result == "Analysis result"
                    mock_process.assert_called_once_with(
                        command="trace",
                        benchmark_run_id="bench_123",
                        task_id="task_456",
                        trace_id="trace_789",
                    )

    def test_trace_process_trace_not_found(self):
        """Test trace_process when trace not found."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            with patch(
                "fundamental_ocean.analyze.kraken_client.Ocean"
            ) as mock_ocean_class:
                mock_ocean = Mock()
                mock_ocean.executions.get.return_value = None
                mock_ocean_class.return_value = mock_ocean

                client = KrakenAgentClient()
                result = client.trace_process("trace_789")

                assert KRAKEN_ERROR_PREFIX in result
                assert "not found" in result

    def test_process_trace_command_missing_trace_id(self):
        """Test _process with trace command but missing trace_id."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            client = KrakenAgentClient()

            result = client._process(command="trace", benchmark_run_id="bench_123")

            assert KRAKEN_ERROR_PREFIX in result
            assert "trace_id is required" in result

    def test_process_exception_handling(self):
        """Test _process handles exceptions."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            client = KrakenAgentClient()

            with patch.object(
                client, "_process_summary", side_effect=Exception("Test error")
            ):
                result = client._process(
                    command="summary", benchmark_run_id="bench_123"
                )

                assert KRAKEN_ERROR_PREFIX in result
                assert "Test error" in result

    def test_combine_trace_analyses(self):
        """Test _combine_trace_analyses combines analyses correctly."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            client = KrakenAgentClient()

            trace_analyses = [
                {"trace_id": "trace_1", "analysis": "Analysis 1"},
                {"trace_id": "trace_2", "analysis": "Analysis 2"},
            ]

            with patch.object(
                client, "_call_llm_for_analysis", return_value="Combined analysis"
            ) as mock_llm:
                result = client._combine_trace_analyses(trace_analyses, "bench_123")

                assert result == "Combined analysis"
                mock_llm.assert_called_once()
                # Verify the prompt contains both analyses
                call_args = mock_llm.call_args[0][0]
                assert "trace_1" in call_args
                assert "Analysis 1" in call_args
                assert "Analysis 2" in call_args

    def test_combine_trace_analyses_exception(self):
        """Test _combine_trace_analyses handles exceptions."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            client = KrakenAgentClient()

            trace_analyses = [{"trace_id": "trace_1", "analysis": "Analysis 1"}]

            with patch.object(
                client, "_call_llm_for_analysis", side_effect=Exception("LLM error")
            ):
                result = client._combine_trace_analyses(trace_analyses, "bench_123")

                assert KRAKEN_ERROR_PREFIX in result
                assert "LLM error" in result

    def test_combine_task_analyses(self):
        """Test _combine_task_analyses combines analyses correctly."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            client = KrakenAgentClient()

            task_analyses = [
                {"task_id": "task_1", "analysis": "Task Analysis 1"},
                {"task_id": "task_2", "analysis": "Task Analysis 2"},
            ]

            with patch.object(
                client, "_call_llm_for_analysis", return_value="Combined task analysis"
            ) as mock_llm:
                result = client._combine_task_analyses(task_analyses, "bench_123")

                assert result == "Combined task analysis"
                mock_llm.assert_called_once()
                # Verify the prompt contains both analyses
                call_args = mock_llm.call_args[0][0]
                assert "task_1" in call_args
                assert "Task Analysis 1" in call_args
                assert "Task Analysis 2" in call_args

    def test_combine_task_analyses_exception(self):
        """Test _combine_task_analyses handles exceptions."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            client = KrakenAgentClient()

            task_analyses = [{"task_id": "task_1", "analysis": "Analysis 1"}]

            with patch.object(
                client, "_call_llm_for_analysis", side_effect=Exception("LLM error")
            ):
                result = client._combine_task_analyses(task_analyses, "bench_123")

                assert KRAKEN_ERROR_PREFIX in result
                assert "LLM error" in result

    def test_task_process(self):
        """Test task_process method."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            client = KrakenAgentClient()

            with patch.object(
                client, "_process_task", return_value="Task analysis"
            ) as mock_process:
                result = client.task_process("bench_123", "task_456")

                assert result == "Task analysis"
                mock_process.assert_called_once_with("bench_123", "task_456")

    def test_summary_process(self):
        """Test summary_process method."""
        with patch("fundamental_ocean.analyze.kraken_client.get_modal_url"):
            client = KrakenAgentClient()

            with patch.object(
                client, "_process_summary", return_value="Summary analysis"
            ) as mock_process:
                result = client.summary_process("bench_123")

                assert result == "Summary analysis"
                mock_process.assert_called_once_with("bench_123")
