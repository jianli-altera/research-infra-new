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
    REPORT_PLANNER_PROMPT,
    REPORT_WRITER_PROMPT,
    REPORT_FINALIZER_PROMPT,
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
            max_tokens=64000  # Increased for comprehensive report generation
        )
        
        # No tool binding - all tools handled programmatically
        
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

    
    def _planner_agent(self, state: ReportAgentState) -> ReportAgentState:
        """Planner agent - creates the report structure and plan using tools."""
        
        instruction = state["context"]["instruction"]
        benchmark_run_id = state["context"].get("benchmark_run_id", "unknown_benchmark")
        
        prompt = REPORT_PLANNER_PROMPT
        
        # Use tools to gather information about available files and actively use grep
        files_info = ""
        compiled_grep_data = ""
        try:
            # List files in the benchmark directory
            files_list = TOOLS["list_files"].invoke({"directory": f"fundamental_ocean/analyze/files/{benchmark_run_id}"})
            files_info = f"\n\nAvailable research files:\n{files_list}"
        
            
            # Actively use grep to search for programmatic_details and extract focused content
            grep_results = []
            
            # Get task_id from context to search for exact task analysis file
            task_id = state["context"].get("task_id", "unknown_task")
            task_analysis_file = f"task_analysis_{task_id}.md"
            
            if task_analysis_file:
                try:
                    grep_results.append(f"=== {task_analysis_file} ===\n")
                    
                    # Search for programmatic_details specifically (hardcoded as requested)
                    # The grep tool now handles extraction automatically
                    programmatic_results = TOOLS["grep"].invoke({
                        "pattern": "programmatic_details",
                        "filename": task_analysis_file,
                        "directory": f"fundamental_ocean/analyze/files/{benchmark_run_id}"
                    })
                    grep_results.append(f"Programmatic Details: {programmatic_results}\n")
                    
                    # Use LLM to analyze programmatic_details and find relevant words to grep for
                    if "Found programmatic_details field with value:" in programmatic_results:
                        try:
                            # Extract the programmatic_details value
                            programmatic_value = programmatic_results.split("Found programmatic_details field with value: ")[1]
                            
                            # Use LLM to analyze the programmatic_details and suggest relevant grep patterns
                            analysis_prompt = f"""Analyze this programmatic_details content and suggest 3-5 specific words or phrases that would be most relevant to grep for in the same file to understand the failure better:

                            Programmatic Details: {programmatic_value}

                            Focus on:
                            - Error types or failure modes mentioned
                            - Specific technical terms or concepts
                            - Data types, formats, or structures mentioned
                            - Comparison terms (expected vs actual)

                            Return only a comma-separated list of words/phrases, no explanations."""

                            from langchain_anthropic import ChatAnthropic
                            llm = ChatAnthropic(model="claude-sonnet-4-5-20250929", temperature=0, max_tokens=200)
                            
                            analysis_response = llm.invoke([{"role": "user", "content": analysis_prompt}])
                            suggested_patterns = analysis_response.content.strip().split(',')
                            
                            # Clean up the patterns
                            suggested_patterns = [pattern.strip() for pattern in suggested_patterns if pattern.strip()]
                            
                            grep_results.append(f"LLM suggested patterns: {', '.join(suggested_patterns)}\n")
                            
                            # Grep for the LLM-suggested patterns
                            for pattern in suggested_patterns:
                                try:
                                    pattern_results = TOOLS["grep"].invoke({
                                        "pattern": pattern,
                                        "filename": task_analysis_file,
                                        "directory": f"fundamental_ocean/analyze/files/{benchmark_run_id}"
                                    })
                                    if "No matches found" not in pattern_results:
                                        grep_results.append(f"Pattern '{pattern}': {pattern_results}\n")
                                except Exception as e:
                                    grep_results.append(f"Error searching for '{pattern}': {str(e)}\n")
                                    
                        except Exception as e:
                            grep_results.append(f"Error in LLM analysis: {str(e)}\n")
                    
                    # Let the agent determine other relevant patterns based on the user query
                    grep_results.append(f"Task analysis file available for analysis: {task_analysis_file}\n")
                    grep_results.append(f"Additional grep patterns can be used based on user query: {instruction}\n\n")
                    
                except Exception as e:
                    grep_results.append(f"Error in grep for {task_analysis_file}: {str(e)}\n\n")
            else:
                grep_results.append(f"No task analysis file found for task_id: {task_id}. Expected: {task_analysis_file}\n")
                grep_results.append(f"Available files: {files_list}\n")
            
            compiled_grep_data = "\n".join(grep_results)
            
        except Exception as e:
            files_info = f"\n\nError listing files: {str(e)}"
            compiled_grep_data = f"Error compiling grep data: {str(e)}"
        
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=f"""Create a report plan for: {instruction}{files_info}

Compiled grep data:
{compiled_grep_data}

The planner agent has already performed comprehensive grep searches on the task analysis file. Use this compiled data to create a focused report plan.""")
        ]
        
        response = self.llm.invoke(messages)
        state["report_plan"] = response.content
        state["messages"].append(response)
        
        return state
    
    def _writer_agent(self, state: ReportAgentState) -> ReportAgentState:
        """Writer agent - writes the report content using tools to read files."""
        
        instruction = state["context"]["instruction"]
        report_plan = state["report_plan"] or ""
        benchmark_run_id = state["context"].get("benchmark_run_id", "unknown_benchmark")
        
        prompt = REPORT_WRITER_PROMPT
        
        # Provide file information for strategic grep usage
        research_content = ""
        
        try:
            # List files available for grep analysis
            files_list = TOOLS["list_files"].invoke({"directory": f"fundamental_ocean/analyze/files/{benchmark_run_id}"})
            research_content = f"\n\nAvailable files for grep analysis:\n{files_list}\n\n"
            research_content += f"Use grep strategically to extract relevant content based on the report plan and user query: {instruction}\n\n"
            
        except Exception as e:
            research_content = f"\n\n--- Error listing files: {str(e)} ---\n"
        
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=f"""Write the report content based on this plan:

{report_plan}

Research content:{research_content}

Original instruction: {instruction}""")
        ]
        
        response = self.llm.invoke(messages)
        # Handle grep tool calls if any
        if hasattr(response, 'tool_calls') and response.tool_calls:
            # Execute grep tool calls and get results
            tool_results = []
            for tool_call in response.tool_calls:
                try:
                    tool_name = tool_call['name']
                    tool_args = tool_call['args']
                    if tool_name == "grep":
                        tool_result = TOOLS["grep"].invoke(tool_args)
                        tool_results.append(f"Grep result: {tool_result}")
                    else:
                        tool_results.append(f"Unknown tool: {tool_name}")
                except Exception as e:
                    tool_results.append(f"Tool {tool_call['name']} error: {str(e)}")
            
            # Add tool results to the response content
            if tool_results:
                response.content += f"\n\nTool Results:\n" + "\n".join(tool_results)
        
        state["report_content"] = response.content
        state["messages"].append(response)
        
        return state
    
    def _finalizer_agent(self, state: ReportAgentState) -> ReportAgentState:
        """Finalizer agent - polishes and finalizes the report using tools."""
        
        instruction = state["context"]["instruction"]
        report_content = state["report_content"] or ""
        output_mode = state["context"]["output_mode"]
        benchmark_run_id = state["context"].get("benchmark_run_id", "unknown_benchmark")
        
        prompt = REPORT_FINALIZER_PROMPT
        
        # Use tools to save the report if needed
        try:
            # Save the report to a file using the write_file tool
            save_result = TOOLS["write_file"].invoke({
                "content": report_content,
                "filename": "final_report.md",
                "benchmark_run_id": benchmark_run_id
            })
            state["messages"].append(AIMessage(content=f"Report saved: {save_result}"))
        except Exception as e:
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
        
        return state
    
    def process(self, instruction: str, research_files: List[str], 
                output_mode: Dict[str, str], benchmark_run_id: str = "unknown_benchmark", task_id: str = "unknown_task") -> str:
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
            # Create initial state with context
            initial_state = {
                "messages": [HumanMessage(content=instruction)],
                "context": {
                    "instruction": instruction,
                    "benchmark_run_id": benchmark_run_id,
                    "task_id": task_id,
                    "output_mode": output_mode,
                    "research_files": research_files,
                    "report_sections": []
                },
                "current_agent": "planner_agent",
                "report_plan": None,
                "report_content": "",
                "current_section": None
            }
            
            # Create config with thread_id
            config = {"configurable": {"thread_id": "report_session"}}
            
            # Execute the report generation workflow
            result = self.graph.invoke(initial_state, config=config)
            
            # Extract the final report content
            return result.get("report_content", "No report generated.")
            
        except Exception as e:
            logger.error(f"Error in report generation: {e}")
            return f"Error generating report: {str(e)}"