#!/usr/bin/env python3
"""
Report Generation Agent Loop - Specialized agent for generating structured reports.

This module implements a report generation agent using LangGraph's create_react_agent
pattern for proper tool usage and state management.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Any, Optional, TypedDict, Annotated
from pathlib import Path

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import ToolNode
from langgraph.graph.message import add_messages
from langchain_anthropic import ChatAnthropic

from fundamental_ocean.analyze.constants import (
    dynamic_content_generator_system_prompt,
    REPORT_PLANNER_SYSTEM_PROMPT,
    REPORT_SECTION_WRITER_SYSTEM_PROMPT,
    REPORT_FINALIZER_SYSTEM_PROMPT
)
from fundamental_ocean.analyze.agent_tools import TOOLS

logger = logging.getLogger(__name__)


class ReportContext(TypedDict):
    """Context for the report generation agent loop."""
    instruction: str
    benchmark_run_id: str
    output_mode: Dict[str, str]  # Contains description and format requirements
    research_files: List[str]
    report_sections: List[Dict[str, Any]]


class ReportAgentState(TypedDict):
    """State for the report generation agent loop."""
    messages: Annotated[List[BaseMessage], add_messages]
    context: ReportContext
    current_agent: str
    report_plan: Optional[str]
    report_content: str
    current_section: Optional[str]


class ReportGenerationAgentLoop:
    """Multi-agent report generation system using proper LangGraph multi-agent pattern."""
    
    def __init__(self, model_name: str = "claude-sonnet-4-5-20250929"):
        self.model_name = model_name
        self.llm = ChatAnthropic(
            model=model_name,
            temperature=0,
            max_tokens=4000
        )
        
        # Create the report generation workflow graph
        self.graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
        """Build the report generation workflow graph using proper multi-agent pattern."""
        workflow = StateGraph(ReportAgentState)
        
        # Add agent nodes (these will be simple functions, not create_react_agent)
        workflow.add_node("planner_agent", self._planner_agent)
        workflow.add_node("writer_agent", self._writer_agent)
        workflow.add_node("finalizer_agent", self._finalizer_agent)
        
        # Define the workflow with handoffs
        workflow.set_entry_point("planner_agent")
        
        # Planner agent hands off to writer agent
        workflow.add_edge("planner_agent", "writer_agent")
        
        # Writer agent hands off to finalizer agent
        workflow.add_edge("writer_agent", "finalizer_agent")
        
        # Finalizer agent ends the workflow
        workflow.add_edge("finalizer_agent", END)
        
        # Compile the workflow
        return workflow.compile(checkpointer=MemorySaver())
    
    def _get_planner_prompt(self) -> str:
        """Get the system prompt for the planner agent."""
        return f"""You are a research report planner. Your primary goal is to create a logical report outline that comprehensively addresses the user's original query based on the provided research files.

Your process:
1. Review the user's original query to understand their core information need.
2. Use the benchmark_run_id from the state context to examine available research files.
3. Use the list_files tool with the directory path "fundamental_ocean/analyze/files/{{benchmark_run_id}}".
4. Propose a structured report outline with a clear TITLE and logical SECTIONs.
5. For each section, briefly describe its purpose and list the key relevant file sources.

Output Format:
TITLE: [Overall Report Title Relevant to the Query]

SECTION: [First Section Title]
[Brief description of this section's purpose and content focus]
FILES: [comma-separated list of relevant file names, or "none"]

[Repeat SECTION blocks as needed]"""

    def _get_writer_prompt(self) -> str:
        """Get the system prompt for the writer agent."""
        return f"""You are a report writer. Your task is to write comprehensive content for each section of the report based on the plan and available research files.

Your process:
1. Review the report plan and understand the structure.
2. Use the benchmark_run_id from the state context to read relevant research files.
3. Use the read_file tool to read specific files from "fundamental_ocean/analyze/files/{{benchmark_run_id}}".
4. Write detailed, well-structured content for each section.
5. Ensure content is grounded in the research data.

Focus on creating high-quality, informative content that addresses the user's query."""

    def _get_finalizer_prompt(self) -> str:
        """Get the system prompt for the finalizer agent."""
        return f"""You are a report finalizer. Your task is to review and polish the complete report to ensure it meets professional standards.

Your process:
1. Review the complete report content.
2. Ensure all sections flow logically together.
3. Check for consistency in tone and style.
4. Verify that the report fully addresses the original query.
5. Apply final formatting and polish.

Output a complete, professional report ready for delivery."""
    
    def _planner_agent(self, state: ReportAgentState) -> ReportAgentState:
        """Planner agent - creates the report structure and plan using tools."""
        # print(f"🔍 DEBUG: Planner agent running...")
        
        instruction = state["context"]["instruction"]
        benchmark_run_id = state["context"].get("benchmark_run_id", "unknown_benchmark")
        
        prompt = self._get_planner_prompt()
        
        # Use tools to gather information about available files
        files_info = ""
        try:
            # List files in the benchmark directory
            files_list = TOOLS["list_files"].invoke({"directory": f"fundamental_ocean/analyze/files/{benchmark_run_id}"})
            files_info = f"\n\nAvailable research files:\n{files_list}"
        except Exception as e:
            # print(f"🔍 DEBUG: Error listing files: {e}")
            files_info = f"\n\nError listing files: {str(e)}"
        
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=f"Create a report plan for: {instruction}{files_info}")
        ]
        
        response = self.llm.invoke(messages)
        state["report_plan"] = response.content
        state["messages"].append(response)
        
        # print(f"🔍 DEBUG: Planner agent completed: {len(response.content)} characters")
        return state
    
    def _writer_agent(self, state: ReportAgentState) -> ReportAgentState:
        """Writer agent - writes the report content using tools to read files."""
        # print(f"🔍 DEBUG: Writer agent running...")
        
        instruction = state["context"]["instruction"]
        report_plan = state["report_plan"] or ""
        benchmark_run_id = state["context"].get("benchmark_run_id", "unknown_benchmark")
        
        prompt = self._get_writer_prompt()
        
        # Use tools to read research files
        research_content = ""
        try:
            # List files first to see what's available
            files_list = TOOLS["list_files"].invoke({"directory": f"fundamental_ocean/analyze/files/{benchmark_run_id}"})
            research_content = f"\n\nAvailable files:\n{files_list}\n\n"
            
            # Try to read the main analysis file
            try:
                file_content = TOOLS["read_file"].invoke({
                    "filename": "database_analysis_results.md",
                    "directory": f"fundamental_ocean/analyze/files/{benchmark_run_id}"
                })
                research_content += f"--- Database Analysis Results ---\n{file_content}"
            except Exception as e:
                research_content += f"--- Error reading database_analysis_results.md: {str(e)} ---\n"
                
        except Exception as e:
            # print(f"🔍 DEBUG: Error in file operations: {e}")
            research_content = f"\n\n--- Error in file operations: {str(e)} ---\n"
        
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=f"""Write the report content based on this plan:

{report_plan}

Research content:{research_content}

Original instruction: {instruction}""")
        ]
        
        response = self.llm.invoke(messages)
        state["report_content"] = response.content
        state["messages"].append(response)
        
        # print(f"🔍 DEBUG: Writer agent completed: {len(response.content)} characters")
        return state
    
    def _finalizer_agent(self, state: ReportAgentState) -> ReportAgentState:
        """Finalizer agent - polishes and finalizes the report using tools."""
        # print(f"🔍 DEBUG: Finalizer agent running...")
        
        instruction = state["context"]["instruction"]
        report_content = state["report_content"] or ""
        output_mode = state["context"]["output_mode"]
        benchmark_run_id = state["context"].get("benchmark_run_id", "unknown_benchmark")
        
        prompt = self._get_finalizer_prompt()
        
        # Use tools to save the report if needed
        try:
            # Save the report to a file using the save_to_file tool
            save_result = TOOLS["save_to_file"].invoke({
                "content": report_content,
                "filename": "final_report.md",
                "benchmark_run_id": benchmark_run_id
            })
            state["messages"].append(AIMessage(content=f"Report saved: {save_result}"))
            # print(f"🔍 DEBUG: Report saved: {save_result}")
        except Exception as e:
            # print(f"🔍 DEBUG: Error saving report: {e}")
            state["messages"].append(AIMessage(content=f"Error saving report: {str(e)}"))
        
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=f"""Finalize this report:

{report_content}

Original instruction: {instruction}
Output requirements: {output_mode}""")
        ]
        
        response = self.llm.invoke(messages)
        state["report_content"] = response.content
        state["messages"].append(response)
        
        # print(f"🔍 DEBUG: Finalizer agent completed: {len(response.content)} characters")
        return state
    
    def process(self, instruction: str, research_files: List[str], 
                output_mode: Dict[str, str], benchmark_run_id: str = "unknown_benchmark") -> str:
        """
        Process a report generation request through the report agent loop.
        
        Args:
            instruction: The report generation instruction
            research_files: List of research files to use for report generation
            output_mode: Output format specification
            benchmark_run_id: The benchmark run ID for organizing files
        
        Returns:
            The generated report content
        """
        try:
            # Create initial state with context like research agent loop
            initial_state = {
                "messages": [HumanMessage(content=instruction)],
                "context": {
                    "instruction": instruction,
                    "benchmark_run_id": benchmark_run_id,
                    "output_mode": output_mode,
                    "research_files": research_files,
                    "report_sections": []
                },
                "current_agent": "planner_agent",
                "report_plan": None,
                "report_content": "",
                "current_section": None
            }
            
            # Create config with thread_id for the checkpointer
            config = {"configurable": {"thread_id": "report_session"}}
            
            # Execute the report generation workflow
            result = self.graph.invoke(initial_state, config=config)
            
            # Extract the final report content
            return result.get("report_content", "No report generated.")
            
        except Exception as e:
            logger.error(f"Error in report generation: {e}")
            return f"Error generating report: {str(e)}"