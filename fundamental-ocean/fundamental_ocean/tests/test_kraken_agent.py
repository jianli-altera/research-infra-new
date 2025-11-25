"""Tests for kraken_agent module."""

import pytest
from unittest.mock import Mock, patch, MagicMock
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from fundamental_ocean.analyze.kraken_agent import KrakenAgent, AgentState


class TestKrakenAgent:
    """Test KrakenAgent class initialization and basic functionality."""

    def test_init_default_model(self):
        """Test initialization with default model."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic"):
            agent = KrakenAgent()
            assert agent.model_name == "claude-sonnet-4-5-20250929"
            assert len(agent.tools) == 3

    def test_init_custom_model(self):
        """Test initialization with custom model."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic"):
            agent = KrakenAgent(model_name="custom-model")
            assert agent.model_name == "custom-model"

    def test_get_available_tools(self):
        """Test get_available_tools returns correct tool names."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic"):
            agent = KrakenAgent()
            tools = agent.get_available_tools()
            assert "get_trace" in tools
            assert "get_file" in tools
            assert "query_excel" in tools
            assert len(tools) == 3

    def test_should_continue_with_tool_calls(self):
        """Test _should_continue returns 'continue' when message has tool calls."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic"):
            agent = KrakenAgent()

            # Create a mock message with tool calls
            mock_message = Mock()
            mock_message.tool_calls = [{"name": "get_trace", "args": {}}]

            state = {"messages": [mock_message]}
            result = agent._should_continue(state)

            assert result == "continue"

    def test_should_continue_without_tool_calls(self):
        """Test _should_continue returns 'end' when message has no tool calls."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic"):
            agent = KrakenAgent()

            # Create a mock message without tool calls
            mock_message = Mock()
            mock_message.tool_calls = []

            state = {"messages": [mock_message]}
            result = agent._should_continue(state)

            assert result == "end"

    def test_should_continue_no_tool_calls_attribute(self):
        """Test _should_continue returns 'end' when message lacks tool_calls attribute."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic"):
            agent = KrakenAgent()

            # Create a mock message without tool_calls attribute
            mock_message = Mock(spec=["content"])
            mock_message.content = "Final answer"

            state = {"messages": [mock_message]}
            result = agent._should_continue(state)

            assert result == "end"

    def test_call_model(self):
        """Test _call_model invokes the LLM correctly."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic") as mock_chat:
            mock_llm = Mock()
            mock_response = AIMessage(content="Test response")
            mock_llm.invoke.return_value = mock_response
            mock_llm.bind_tools.return_value = mock_llm

            agent = KrakenAgent()
            agent.llm_with_tools = mock_llm

            state = {"messages": [HumanMessage(content="Test query")]}
            result = agent._call_model(state)

            mock_llm.invoke.assert_called_once()
            assert result["messages"] == [mock_response]

    def test_analyze_with_recursion_limit_error(self):
        """Test analyze handles recursion limit errors with retries."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic"):
            agent = KrakenAgent()

            # Mock the graph to raise recursion limit error
            with patch.object(agent, "graph") as mock_graph:
                mock_graph.invoke.side_effect = Exception("recursion limit exceeded")

                result = agent.analyze("Test query", max_retries=2)

                assert "recursion limit" in result.lower()
                assert mock_graph.invoke.call_count == 3  # Initial + 2 retries

    def test_analyze_extracts_final_report(self):
        """Test analyze extracts content after 'Final Report' marker."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic"):
            agent = KrakenAgent()

            # Mock the graph to return a message with Final Report
            mock_message = AIMessage(
                content="Some preamble\n\nFinal Report:\n\nThis is the actual report content"
            )

            with patch.object(agent, "graph") as mock_graph:
                mock_graph.invoke.return_value = {
                    "messages": [
                        SystemMessage(content="System"),
                        HumanMessage(content="Query"),
                        mock_message,
                    ]
                }

                result = agent.analyze("Test query")

                assert result == "This is the actual report content"
                assert "Final Report" not in result

    def test_analyze_no_final_report_marker(self):
        """Test analyze returns full content when no 'Final Report' marker."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic"):
            agent = KrakenAgent()

            # Mock the graph to return a message without Final Report marker
            mock_message = AIMessage(content="This is the full response without marker")

            with patch.object(agent, "graph") as mock_graph:
                mock_graph.invoke.return_value = {
                    "messages": [
                        SystemMessage(content="System"),
                        HumanMessage(content="Query"),
                        mock_message,
                    ]
                }

                result = agent.analyze("Test query")

                assert result == "This is the full response without marker"

    def test_analyze_with_system_prompt_cache_control(self):
        """Test analyze handles cache control format for system prompt."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic"):
            with patch(
                "fundamental_ocean.analyze.kraken_agent.get_kraken_system_prompt_for_agent"
            ) as mock_prompt:
                # Return cache control format
                mock_prompt.return_value = [
                    {"text": "System prompt", "cache_control": {"type": "ephemeral"}}
                ]

                agent = KrakenAgent()
                mock_message = AIMessage(content="Response")

                with patch.object(agent, "graph") as mock_graph:
                    mock_graph.invoke.return_value = {"messages": [mock_message]}

                    result = agent.analyze("Test query")

                    # Should handle the list format correctly
                    assert isinstance(result, str)

    def test_analyze_with_plain_string_system_prompt(self):
        """Test analyze handles plain string system prompt."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic"):
            with patch(
                "fundamental_ocean.analyze.kraken_agent.get_kraken_system_prompt_for_agent"
            ) as mock_prompt:
                # Return plain string
                mock_prompt.return_value = "Plain system prompt"

                agent = KrakenAgent()
                mock_message = AIMessage(content="Response")

                with patch.object(agent, "graph") as mock_graph:
                    mock_graph.invoke.return_value = {"messages": [mock_message]}

                    result = agent.analyze("Test query")

                    # Should handle the string format correctly
                    assert isinstance(result, str)

    def test_analyze_with_non_recursion_error(self):
        """Test analyze handles non-recursion errors correctly."""
        with patch("fundamental_ocean.analyze.kraken_agent.ChatAnthropic"):
            agent = KrakenAgent()

            # Mock the graph to raise a different error
            with patch.object(agent, "graph") as mock_graph:
                mock_graph.invoke.side_effect = Exception("Some other error")

                result = agent.analyze("Test query")

                assert "Error during analysis" in result
                assert "Some other error" in result
                # Should only call once, not retry
                assert mock_graph.invoke.call_count == 1
