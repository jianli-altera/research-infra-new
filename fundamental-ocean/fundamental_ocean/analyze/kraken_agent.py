#!/usr/bin/env python3
"""
Kraken Agent

This module implements a simple Kraken agent using LangChain's create_agent
pattern with tools for retrieving agent traces, running on Modal.
"""

import logging
from typing import Any, Dict, List, Union
from langchain_anthropic import ChatAnthropic
from langchain.agents import create_agent
from langchain_core.prompts import PromptTemplate
from langsmith import traceable

from fundamental_ocean.analyze.agent_tools import (
    get_trace_tool,
    get_file_tool,
    query_excel_tool,
)
from fundamental_ocean.analyze.constants import (
    KRAKEN_ERROR_PREFIX,
    get_kraken_system_prompt_for_agent,
)

logger = logging.getLogger(__name__)


class KrakenAgent:
    """
    Simple Kraken agent using create_agent pattern.

    This is a single agent system that can analyze agent execution traces
    using the Ocean SDK to retrieve trace data, running on Modal.
    """

    def __init__(self, model_name: str = "claude-sonnet-4-5-20250929"):
        """Initialize the Kraken agent with prompt caching support."""
        self.model_name = model_name

        # Configure ChatAnthropic
        self.llm = ChatAnthropic(
            model=model_name,
            temperature=0.1,
            max_tokens=4000,
        )

        # Define the tools list
        self.tools = [get_trace_tool, get_file_tool, query_excel_tool]

        # Configure agent with high recursion limit to allow complex traces
        # Note: LangGraph may still have internal limits, so we handle recursion errors gracefully in analyze()
        #
        # Prompt caching: Despite type hints, create_agent accepts list[dict] for system_prompt
        # which enables Anthropic's cache_control structure. This reduces costs by ~90% on
        # repeated requests within 5 minutes by caching the system prompt.
        self.agent = create_agent(
            model=self.llm,
            tools=self.tools,
            system_prompt=get_kraken_system_prompt_for_agent(),
        ).with_config({"recursion_limit": 100})

        logger.info(f"KrakenAgent initialized with model: {model_name} (prompt caching enabled)")

    def _extract_result(self, result: Union[Dict[str, Any], Any]) -> str:
        """
        Extract the final message content from an agent response.

        Args:
            result: The agent response object (typically a dict with 'messages' key)

        Returns:
            The extracted content as a string
        """
        if isinstance(result, dict):
            # Check if result has 'messages' key
            if 'messages' in result:
                messages = result['messages']
                if messages and len(messages) > 0:
                    # Get the last message (should be the final response)
                    last_message = messages[-1]
                    if hasattr(last_message, 'content'):
                        return last_message.content
                    elif isinstance(last_message, dict) and 'content' in last_message:
                        return last_message['content']

            # Try other common locations
            output = result.get("output") or result.get("final") or result.get("response")
            if output:
                return output

        # Fallback: stringify the result
        return str(result)

    @traceable(name="Kraken Agent Analysis", run_type="chain")
    def analyze(self, query: str, max_retries: int = 3) -> str:
        """
        Analyze a query using the ReAct agent.

        Args:
            query: The question or task to analyze
            max_retries: Maximum number of retries on recursion limit errors

        Returns:
            The agent's response
        """
        attempt = 0
        while attempt <= max_retries:
            try:
                if attempt > 0:
                    logger.info(f"Retry attempt {attempt}/{max_retries} for query analysis")
                else:
                    logger.info(f"Analyzing query: {query}")

                result = self.agent.invoke({"messages": [{"role": "user", "content": query}]})
                return self._extract_result(result)

            except Exception as e:
                error_msg = str(e)

                # Check if it's a recursion limit error
                if "recursion limit" in error_msg.lower() or "without hitting a stop condition" in error_msg.lower():
                    if attempt < max_retries:
                        logger.warning(f"Recursion limit reached on attempt {attempt + 1}, retrying...")
                        attempt += 1
                        continue
                    else:
                        logger.error(f"Recursion limit reached after {max_retries} retries, returning partial analysis")
                        # Return a message indicating the agent completed but hit limits
                        return f"{KRAKEN_ERROR_PREFIX} Analysis partially completed. The agent reached its recursion limit after multiple attempts. This may indicate a complex trace that requires manual review."
                else:
                    # For non-recursion errors, log and return error
                    logger.error(f"Error in analysis: {e}")
                    return f"{KRAKEN_ERROR_PREFIX} Error during analysis: {error_msg}"

        # Should never reach here, but just in case
        return f"{KRAKEN_ERROR_PREFIX} Analysis could not be completed after maximum retries."

    def get_available_tools(self) -> List[str]:
        """Get the list of available tools."""
        return [tool.name for tool in self.tools]