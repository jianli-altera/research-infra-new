#!/usr/bin/env python3
"""
Ocean Agent - LangGraph-based agent for analyzing benchmark runs.

Key features:
- Proper tool binding to the model (so tool calls actually fire)
- Safe default Postgres client when `ocean_db` isn't provided
- Reliable "initial summary" generation on the first chat for a run id
- Modular design with separate tools and constants
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from typing import Dict, List, Any, Optional, TypedDict, Annotated
from pathlib import Path

import psycopg2
import psycopg2.extras
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import ToolNode
from langgraph.graph.message import add_messages
from langsmith import traceable

# LangSmith tracing
from langsmith import Client
from langchain_core.tracers import LangChainTracer

from fundamental_ocean.analyze.tools import DatabaseTools
from fundamental_ocean.analyze.constants import SYSTEM_PROMPT, DEFAULT_MODELS, DEFAULT_TEMPERATURE
from fundamental_ocean.analyze.summary_generator import SummaryGenerator


class AgentState(TypedDict):
    """State for the Ocean Agent."""
    messages: Annotated[List[BaseMessage], add_messages]
    system_context: Optional[str]


class PostgresDB:
    """Simple PostgresDB wrapper for raw SQL execution."""

    def __init__(self, dsn: Optional[str]):
        if not dsn:
            raise RuntimeError(
                "No DATABASE_URL available. Set DATABASE_URL or install fundamental_ocean."
            )
        self._dsn = dsn

    @traceable(name="SQL Query", run_type="tool")
    def execute_raw_query(self, sql: str) -> List[Dict[str, Any]]:
        with psycopg2.connect(self._dsn) as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
                cur.execute(sql)
                return [dict(row) for row in cur.fetchall()]


class OceanAgent:
    """Ocean Agent for analyzing benchmark runs."""

    def __init__(
        self,
        model_name: str = "claude-3-5-sonnet-20241022",
        temperature: float = DEFAULT_TEMPERATURE,
        use_anthropic: bool = True,
        ocean_db: Optional[PostgresDB] = None,
        benchmark_run_id: Optional[str] = None,
        enable_tracing: bool = True,
    ):
        """
        Args:
            model_name: Model name to use
            temperature: Temperature for the model
            use_anthropic: Whether to use Anthropic (True) or OpenAI (False)
            ocean_db: Ocean database instance
            benchmark_run_id: Optional benchmark run ID to generate initial summary for
            enable_tracing: Whether to enable LangSmith tracing
        """
        self.model_name = model_name
        self.temperature = temperature
        self.use_anthropic = use_anthropic
        self.benchmark_run_id = benchmark_run_id
        self.current_datetime = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.enable_tracing = enable_tracing
        
        # Setup LangSmith tracing
        self.tracer = None
        if enable_tracing:
            try:
                # Initialize LangSmith client
                self.langsmith_client = Client()
                self.tracer = LangChainTracer()
            except Exception as e:
                print(f"LangSmith tracing disabled: {e}")
                self.tracer = None
        
        # Initialize database connection
        if ocean_db:
            self.ocean_db = ocean_db
        else:
            dsn = os.getenv("DATABASE_URL")
            self.ocean_db = PostgresDB(dsn)
        
        # Initialize LLM with fallback support
        self.llm = self._initialize_llm_with_fallback(model_name, temperature, use_anthropic)
        self.primary_llm_failed = False
        self.fallback_llm = None
        
        # Initialize tools
        self.db_tools = DatabaseTools(self.ocean_db)
        # Create a separate summary generator to avoid state conflicts
        self.summary_generator = SummaryGenerator(self.ocean_db, self.current_datetime, self.llm, agent=self)
        
        # Create SQL tool
        self.run_sql_tool = self.db_tools.make_run_sql_tool()

        # Create summary generation tool
        @tool
        def generate_summary_tool(benchmark_run_id: str) -> str:
            """Generate a comprehensive benchmark summary with detailed analysis.

            Args:
                benchmark_run_id: The benchmark run ID to analyze

            Returns:
                A comprehensive markdown-formatted summary
            """
            return self.summary_generator.generate_initial_summary(benchmark_run_id)

        self.generate_summary_tool = generate_summary_tool
        self.model = self.llm.bind_tools([self.run_sql_tool, self.generate_summary_tool])
        
        # Build the graph (unless child class wants to handle it)
        if not getattr(self, '_skip_graph_build', False):
            self.graph = self._build_graph()
        
        # Generate initial summary if benchmark_run_id is provided
        self.initial_summary = None
        if benchmark_run_id:
            # Defer summary generation until after graph is built
            # This will be called by chat_command.py if needed
            pass
            #self._mark_seen(benchmark_run_id)

    def _initialize_llm_with_fallback(self, model_name: str, temperature: float, use_anthropic: bool):
        """Initialize LLM with fallback support when primary provider is down."""
        llm_kwargs = {
            "model": model_name,
            "temperature": temperature,
        }
        
        if self.tracer:
            llm_kwargs["callbacks"] = [self.tracer]
        
        # Try primary LLM first
        try:
            if use_anthropic:
                print("Attempting to initialize Anthropic LLM...")
                llm = ChatAnthropic(**llm_kwargs)
                # Test the LLM with a simple call
                test_response = llm.invoke([HumanMessage(content="Hello")])
                print("Anthropic LLM initialized successfully")
                return llm
            else:
                print("Attempting to initialize OpenAI LLM...")
                llm = ChatOpenAI(**llm_kwargs)
                # Test the LLM with a simple call
                test_response = llm.invoke([HumanMessage(content="Hello")])
                print("OpenAI LLM initialized successfully")
                return llm
                
        except Exception as e:
            print(f"Primary LLM failed: {e}")
            print("Attempting fallback LLM...")
            
            # Fallback to GPT (OpenAI) regardless of primary choice
            try:
                print("Attempting fallback to GPT...")
                fallback_model = "gpt-4o"  # Use GPT-4o as fallback
                fallback_kwargs = {
                    "model": fallback_model,
                    "temperature": temperature,
                }
                if self.tracer:
                    fallback_kwargs["callbacks"] = [self.tracer]
                
                llm = ChatOpenAI(**fallback_kwargs)
                test_response = llm.invoke([HumanMessage(content="Hello")])
                print(f"Fallback to GPT successful (model: {fallback_model})")
                return llm
                    
            except Exception as fallback_error:
                print(f"Both primary and GPT fallback LLMs failed!")
                print(f"Primary error: {e}")
                print(f"GPT fallback error: {fallback_error}")
                raise RuntimeError(f"Unable to initialize any LLM. Primary: {e}, GPT Fallback: {fallback_error}")
    
    def _ensure_llm_working(self):
        """Ensure LLM is working, switch to fallback if needed."""
        if self.primary_llm_failed and self.fallback_llm is not None:
            return self.fallback_llm
        
        try:
            # Test the current LLM
            test_response = self.llm.invoke([HumanMessage(content="test")])
            return self.llm
        except Exception as e:
            print(f"Primary LLM failed during runtime: {e}")
            print("Switching to GPT fallback...")
            
            if self.fallback_llm is None:
                # Initialize fallback LLM
                try:
                    fallback_kwargs = {
                        "model": "gpt-4o",
                        "temperature": self.temperature,
                    }
                    if self.tracer:
                        fallback_kwargs["callbacks"] = [self.tracer]
                    
                    self.fallback_llm = ChatOpenAI(**fallback_kwargs)
                    test_response = self.fallback_llm.invoke([HumanMessage(content="test")])
                    print("GPT fallback initialized successfully")
                except Exception as fallback_error:
                    print(f"GPT fallback also failed: {fallback_error}")
                    raise RuntimeError(f"Both primary and fallback LLMs failed. Primary: {e}, GPT: {fallback_error}")
            
            self.primary_llm_failed = True
            return self.fallback_llm

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph workflow."""
        tools = [self.run_sql_tool, self.generate_summary_tool]
        tool_node = ToolNode(tools)

        workflow = StateGraph(AgentState)
        workflow.add_node("agent", self._call_model)
        workflow.add_node("tools", tool_node)

        workflow.set_entry_point("agent")
        workflow.add_conditional_edges(
            "agent",
            self._should_continue,
            {"continue": "tools", "end": END},
        )
        workflow.add_edge("tools", "agent")

        # Compile the workflow
        return workflow.compile(checkpointer=MemorySaver())

    def _call_model(self, state: AgentState) -> AgentState:
        """Call the chat model, always injecting system context if present."""
        messages = list(state["messages"])
        system_ctx = state.get("system_context")
        
        # Add system context if present
        if system_ctx:
                messages = [SystemMessage(content=system_ctx)] + messages

        # Ensure we have a working LLM (with fallback if needed)
        working_llm = self._ensure_llm_working()
        
        # Update the model with the working LLM
        if working_llm != self.llm:
            self.model = working_llm.bind_tools([self.run_sql_tool])

        response = self.model.invoke(messages)
        return {"messages": [response]}

    def _should_continue(self, state: AgentState) -> str:
        """Determine whether to continue with tools or end."""
        last_message = state["messages"][-1]
        has_calls = hasattr(last_message, "tool_calls") and last_message.tool_calls
        return "continue" if has_calls else "end"

    def chat(self, message: str, benchmark_run_id: str) -> str:
        """
        Chat with the agent about a benchmark run.
        
        Args:
            message: User message
            benchmark_run_id: Benchmark run ID to analyze
            
        Returns:
            Agent response
        """
        # Return pre-generated initial summary if available and this is the first message
        message_clean = message.strip().lower()
        if self.initial_summary and (not message_clean or message_clean in ["hi", "hello", "start", "begin", "summary"]):
            return self.initial_summary

        # Create initial state for the graph
        initial_state = {
            "messages": [HumanMessage(content=message)],
            "system_context": SYSTEM_PROMPT
        }

        # Run the graph with a fresh thread ID to avoid state conflicts
        import time
        thread_id = f"benchmark_{benchmark_run_id}_{int(time.time())}"
        config = {"configurable": {"thread_id": thread_id}}
        
        # Add tracing metadata for LangSmith
        if self.tracer:
            config["metadata"] = {
                "run_name": f"ocean-agent-{benchmark_run_id}",
                "tags": ["ocean-agent", "benchmark-analysis", benchmark_run_id],
                "inputs": {"message": message, "benchmark_run_id": benchmark_run_id}
            }
            # Use the tracer for the entire graph execution
            result = self.graph.invoke(initial_state, config=config, callbacks=[self.tracer])
        else:
            result = self.graph.invoke(initial_state, config=config)
        
        # Extract the final response
        final_message = result["messages"][-1]
        if hasattr(final_message, "content"):
            return final_message.content
        else:
            return str(final_message)

    def generate_summary(self, benchmark_run_id: str) -> str:
        """Generate comprehensive benchmark analysis summary using LangGraph.

        Uses the same LangGraph flow as chat() for consistency.
        """
        # Create initial state with messages asking for summary
        initial_state = {
            "messages": [HumanMessage(content=f"Generate a comprehensive analysis summary for benchmark run {benchmark_run_id} using the generate_summary_tool.")],
            "system_context": "You are a benchmark analysis assistant. Use the generate_summary_tool to create comprehensive summaries."
        }

        # Run the graph with a fresh thread ID to avoid state conflicts
        import time
        thread_id = f"summary_{benchmark_run_id}_{int(time.time())}"
        config = {"configurable": {"thread_id": thread_id}}

        # Add tracing metadata for LangSmith (same as chat)
        if self.tracer:
            config["metadata"] = {
                "run_name": f"ocean-summary-{benchmark_run_id}",
                "tags": ["ocean-agent", "benchmark-summary", benchmark_run_id],
                "inputs": {"benchmark_run_id": benchmark_run_id}
            }
            # Use the tracer for the entire graph execution
            result = self.graph.invoke(initial_state, config=config, callbacks=[self.tracer])
        else:
            result = self.graph.invoke(initial_state, config=config)

        # Extract the summary from tool messages (same pattern as chat)
        from langchain_core.messages import ToolMessage

        for message in reversed(result["messages"]):
            # Check if this is a tool message with our summary
            if isinstance(message, ToolMessage):
                return message.content

        # Fallback to last message
        final_message = result["messages"][-1]
        if hasattr(final_message, "content"):
            return final_message.content
        else:
            return str(final_message)

    def _mark_seen(self, benchmark_run_id: str):
        """Mark a benchmark run as seen."""
        files_dir = Path("files/fundamental_ocean")
        files_dir.mkdir(exist_ok=True)
        
        seen_path = files_dir / f"{benchmark_run_id}.json"
        with open(seen_path, "w") as f:
            json.dump(
                {
                    "benchmark_run_id": benchmark_run_id,
                    "analysis_completed": True,
                    "timestamp": self.current_datetime,
                },
                f,
                indent=2,
            )
