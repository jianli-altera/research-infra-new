#!/usr/bin/env python3
"""
Kraken Agent

This module implements a Kraken agent using LangGraph StateGraph
for analyzing agent execution traces, running on Modal.
"""

import logging
from typing import Annotated, Any, Dict, List, Literal, TypedDict
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import BaseMessage, AIMessage, HumanMessage, ToolMessage, SystemMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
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


# Define the state schema for the graph
class AgentState(TypedDict):
    """State schema for the Kraken agent graph.

    Uses Annotated with add_messages to append messages rather than replace them.
    This is critical for Anthropic's tool calling - tool_result must immediately
    follow the assistant message with the corresponding tool_use.
    """
    messages: Annotated[List[BaseMessage], add_messages]


class KrakenAgent:
    """
    Kraken agent using LangGraph StateGraph.

    This agent analyzes agent execution traces using the Ocean SDK,
    with explicit state management and graph structure.
    """

    def __init__(self, model_name: str = "claude-sonnet-4-5-20250929"):
        """Initialize the Kraken agent with LangGraph StateGraph."""
        self.model_name = model_name

        # Configure ChatAnthropic
        self.llm = ChatAnthropic(
            model=model_name,
            temperature=0.1,
            max_tokens=4000,
        )

        # Define the tools list
        self.tools = [get_trace_tool, get_file_tool, query_excel_tool]

        # Bind tools to the model with cache control
        # The last tool in the list will have cache_control to cache all tools
        self.llm_with_tools = self.llm.bind_tools(
            self.tools,
            cache_control={"type": "ephemeral"}  # This enables caching for all tools
        )

        # Build the graph
        self.graph = self._build_graph()

        logger.info(f"KrakenAgent initialized with model: {model_name} (StateGraph with prompt caching)")

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph StateGraph for the agent."""
        # Create the StateGraph
        workflow = StateGraph(AgentState)

        # Define nodes
        workflow.add_node("call_model", self._call_model)
        workflow.add_node("execute_tools", ToolNode(self.tools))

        # Set entry point
        workflow.set_entry_point("call_model")

        # Add conditional edges
        workflow.add_conditional_edges(
            "call_model",
            self._should_continue,
            {
                "continue": "execute_tools",
                "end": END,
            }
        )

        # Add edge from tools back to model
        workflow.add_edge("execute_tools", "call_model")

        # Compile the graph with recursion limit
        return workflow.compile()

    def _call_model(self, state: AgentState) -> AgentState:
        """
        Call the model with the current state.

        The system message should already be in the state from initialization.
        """
        messages = state["messages"]
        response = self.llm_with_tools.invoke(messages)
        return {"messages": [response]}

    def _should_continue(self, state: AgentState) -> Literal["continue", "end"]:
        """
        Determine whether to continue with tool calls or end.

        Returns:
            "continue" if there are tool calls to execute
            "end" if the model has finished (no tool calls)
        """
        last_message = state["messages"][-1]

        # If the last message has tool calls, continue to execute them
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            return "continue"

        # Otherwise, we're done
        return "end"

    @traceable(name="Kraken Agent Analysis", run_type="chain")
    def analyze(self, query: str, max_retries: int = 3) -> str:
        """
        Analyze a query using the StateGraph agent.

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

                # Get system prompt
                system_prompt_content = get_kraken_system_prompt_for_agent()

                # Handle both string and cache control format
                if isinstance(system_prompt_content, list):
                    # Cache control format - extract the text
                    system_text = system_prompt_content[0]["text"]
                    # Create SystemMessage with cache control in additional_kwargs
                    system_message = SystemMessage(
                        content=system_text,
                        additional_kwargs={"cache_control": {"type": "ephemeral"}}
                    )
                else:
                    # Plain string format
                    system_message = SystemMessage(content=system_prompt_content)

                # Create initial state with system message and user message
                initial_state = {
                    "messages": [
                        system_message,
                        HumanMessage(content=query)
                    ]
                }

                # Invoke the graph with recursion limit
                config = {"recursion_limit": 15}
                final_state = self.graph.invoke(initial_state, config=config)

                # Get the content of the last message (which will be the final AI response)
                content = final_state["messages"][-1].content

                # Extract only the content after "Final Report" if present
                # Handle various formats: "Final Report", "Final Report:", "**Final Report**", etc.
                # TODO: Explore using a more robust approach to extract the final report (non-regex)
                import re
                match = re.search(r'Final Report[:\s]*', content, re.IGNORECASE)
                if match:
                    # Return everything after the "Final Report" marker and any trailing colons/whitespace
                    return content[match.end():].lstrip()

                # If no "Final Report" marker found, return the full content
                return content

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