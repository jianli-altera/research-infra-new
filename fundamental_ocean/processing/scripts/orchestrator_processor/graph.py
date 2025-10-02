from __future__ import annotations

from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from agent.config import Configuration
from agent.nodes.summarize import check_token_count, summarize_node
from agent.nodes.tool_chat import should_continue, tool_chat_node
from agent.nodes.tool_selector import tool_selector_node
from agent.state import AgentState
from agent.tools import all_tools


def build_graph():
    return (
        StateGraph(AgentState, context_schema=Configuration)
        .add_node("chat", tool_chat_node)
        .add_node("tools", ToolNode(all_tools))
        .add_node("tool_selector", tool_selector_node)
        .add_node("summarize", summarize_node)
        .add_edge(START, "tool_selector")
        # Tool selector goes through token check to decide chat or summarize
        .add_conditional_edges(
            "tool_selector",
            check_token_count,
            {
                "chat": "chat",
                "summarize": "summarize",
            },
        )
        # Tools also go through token check
        .add_conditional_edges(
            "tools",
            check_token_count,
            {
                "chat": "chat",
                "summarize": "summarize",
            },
        )
        # Summarize always goes to chat
        .add_edge("summarize", "chat")
        # Chat conditionally continues or ends
        .add_conditional_edges(
            "chat",
            should_continue,
            {
                "tools": "tools",
                "end": END,
            },
        )
        .compile()
    )


graph = build_graph()
