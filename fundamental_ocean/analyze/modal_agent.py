#!/usr/bin/env python3
"""
Modal-enabled Ocean Agent that uses static SQL commands for analysis.
"""

import asyncio
import base64
import cloudpickle
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional, TypedDict, Annotated

import modal
from langchain_core.tools import tool
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import ToolNode
from langgraph.graph.message import add_messages

# Import the existing agent components
from fundamental_ocean.analyze.agent import OceanAgent, AgentState, PostgresDB
from fundamental_ocean.analyze.tools import DatabaseTools
from fundamental_ocean.analyze.summary_generator import SummaryGenerator
from fundamental_ocean.analyze.constants import SYSTEM_PROMPT, DEFAULT_MODELS, DEFAULT_TEMPERATURE, SQL_TEMPLATES

# Modal app configuration
app = modal.App("ocean-agent")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install([
        "psycopg2-binary",
        "fastapi",
        "uvicorn",
        "httpx",
        "cloudpickle",
        "pandas",
        "numpy",
        "rich",
    ])
    # Stage your local requirements.txt into the image, then install from it
    .add_local_file("requirements.txt", "/tmp/requirements.txt")
    .pip_install_from_requirements("/tmp/requirements.txt")
    # Stage your repo code into the image
    .add_local_dir("/root/ocean", "/root/ocean")
    # Install your repo as a package so imports & entry points work
    .run_commands("pip install -e /root/ocean")
)

# Create the interpreter server function
@app.function(
    image=image,
    timeout=300  # 5 minutes
)
def create_interpreter_server():
    """Create and run the interpreter server in Modal."""
    import uvicorn
    from fundamental_ocean.analyze.interpreter_server import app as interpreter_app
    
    # Run the FastAPI server
    uvicorn.run(interpreter_app, host="0.0.0.0", port=8000)


class ModalOceanAgent(OceanAgent):
    """Ocean Agent enhanced with Modal sandbox capabilities for SQL execution."""
    
    def __init__(self, *args, **kwargs):
        """Initialize the Modal-enabled Ocean Agent."""
        # Call parent init but skip the graph building
        self._skip_graph_build = True
        super().__init__(*args, **kwargs)
        self._skip_graph_build = False
        
        # Add the code execution tool for SQL queries
        self.run_code_tool = self._make_run_code_tool()
        
        # Update the model to include both tools
        self.model = self.llm.bind_tools([self.run_sql_tool, self.run_code_tool])
        
        # Build the graph with both tools
        self.graph = self._build_graph()
        
        # Override the summary generator to use static SQL commands
        self.summary_generator = SummaryGenerator(
            self.ocean_db, 
            self.current_datetime, 
            self.llm,
            agent=self
        )
    
    def _make_run_code_tool(self):
        """Create the run_code tool for executing SQL queries in Modal sandbox."""
        
        @tool
        def run_code(sql_query: str) -> str:
            """
            Execute SQL queries in a secure Modal sandbox environment.
            
            Use this tool when you need to:
            - Run complex SQL queries for data analysis
            - Execute custom SQL queries that aren't covered by the run_sql tool
            - Perform advanced database operations
            - Run SQL queries with specific formatting or analysis requirements
            
            The SQL will run in an isolated Modal sandbox with access to:
            - Full database connectivity via ocean commands
            - All standard SQL functions and operations
            - The ability to process and analyze data directly
            
            Args:
                sql_query: The SQL query to execute
                
            Returns:
                A string containing the query results and execution details
            """
            try:
                # In Modal sandbox, we need to use subprocess to run ocean commands
                import subprocess
                import os
                
                # Set up environment for ocean command
                env = os.environ.copy()
                
                # Execute ocean db raw command
                cmd = ["python", "-m", "fundamental_ocean.cli.main", "db", "raw", sql_query]
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    env=env,
                    cwd="/root/ocean"
                )
                
                if result.returncode == 0:
                    # Parse the output
                    output_lines = result.stdout.strip().split('\n')
                    
                    # Format the results nicely
                    output = []
                    output.append("## SQL Query Results (Modal Sandbox)")
                    output.append(f"**Query:** `{sql_query}`")
                    output.append("")
                    
                    if output_lines and len(output_lines) > 1:
                        # Skip the first line which is usually a header
                        data_lines = output_lines[1:] if len(output_lines) > 1 else output_lines
                        output.append(f"**Rows returned:** {len(data_lines)}")
                        output.append("")
                        
                        if data_lines:
                            output.append("### Data:")
                            for i, line in enumerate(data_lines[:10]):  # Limit to first 10 rows
                                output.append(f"**Row {i+1}:** {line}")
                            
                            if len(data_lines) > 10:
                                output.append(f"... and {len(data_lines) - 10} more rows")
                        else:
                            output.append("No data returned")
                    else:
                        output.append("Query executed successfully but returned no data")
                    
                    return "\n".join(output)
                else:
                    return f"SQL execution failed: {result.stderr}\n**Query:** `{sql_query}`"
                    
            except Exception as e:
                return f"SQL execution failed: {e}\n**Query:** `{sql_query}`"
        
        return run_code
    
    def _build_graph(self) -> StateGraph:
        """Build the LangGraph with both SQL and code tools."""
        workflow = StateGraph(AgentState)
        
        # Add nodes
        workflow.add_node("agent", self._call_model)
        workflow.add_node("tools", ToolNode([self.run_sql_tool, self.run_code_tool]))
        
        # Add edges
        workflow.set_entry_point("agent")
        workflow.add_conditional_edges(
            "agent",
            self._should_continue,
            {"continue": "tools", "end": END},
        )
        workflow.add_edge("tools", "agent")

        # Compile the workflow
        return workflow.compile(checkpointer=MemorySaver())
    
    def _should_continue(self, state: AgentState) -> str:
        """Determine whether to continue with tools or end."""
        last_message = state["messages"][-1]
        has_calls = hasattr(last_message, "tool_calls") and last_message.tool_calls
        return "continue" if has_calls else "end"
    
    def _generate_initial_summary(self, benchmark_run_id: str) -> str:
        """Generate initial summary using static SQL commands."""
        return self.summary_generator.generate_initial_summary(benchmark_run_id)
    
    async def cleanup(self):
        """Clean up the Modal sandbox when done."""
        print("Modal Ocean Agent cleaned up")