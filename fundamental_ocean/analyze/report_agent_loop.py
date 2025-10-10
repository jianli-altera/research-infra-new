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
    REPORT_FINALIZER_SUMMARY_PROMPT,
    REPORT_FINALIZER_BENCHMARK_TASK_PROMPT,
    REPORT_FINALIZER_QUERY_PROMPT,
    SEARCH_STRATEGY_PROMPT,
    DETECTIVE_ANALYSIS_PROMPT,
)
from fundamental_ocean.analyze.agent_tools import TOOLS, FileType

logger = logging.getLogger(__name__)


class ReportContext(TypedDict):
    """Context for the report generation agent loop."""
    instruction: str
    benchmark_run_id: str
    output_mode: Dict[str, str]  # Contains description and format requirements
    research_files: List[str]
    report_sections: List[Dict[str, Any]]
    command_type: str  # "summary", "benchmark-task", or "query"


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
        workflow.add_node("error_analysis_agent", self._error_analysis_agent)
        workflow.add_node("finalizer_agent", self._finalizer_agent)
        
        # Define the workflow with handoffs
        workflow.set_entry_point("planner_agent")
        
        # Planner agent hands off to error analysis agent (for benchmark-task) or finalizer agent (for others)
        workflow.add_conditional_edges(
            "planner_agent",
            lambda state: "error_analysis_agent" if state["context"].get("command_type") == "benchmark-task" else "finalizer_agent",
            {
                "error_analysis_agent": "error_analysis_agent",
                "finalizer_agent": "finalizer_agent"
            }
        )
        
        # Error analysis agent hands off to finalizer agent
        workflow.add_edge("error_analysis_agent", "finalizer_agent")
        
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
            files_list = TOOLS["list_files"].invoke({"directory": benchmark_run_id})
            files_info = f"\n\nAvailable research files:\n{files_list}"

            # For non-benchmark-task commands, just use basic file listing
            compiled_grep_data = ""
            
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
        
        # removed to lower latency
        # response = self.llm.invoke(messages)
        # state["report_plan"] = response.content
        # state["messages"].append(response)
        
        return state
    
    def _error_analysis_agent(self, state: ReportAgentState) -> ReportAgentState:
        """Error analysis agent - performs detailed error analysis for benchmark-task commands."""
        
        benchmark_run_id = state["context"].get("benchmark_run_id", "unknown_benchmark")
        
        try:
            # Get task_id from context to search for exact task analysis file
            task_id = state["context"].get("task_id", "unknown_task")
            
            analysis_results = []
            analysis_results.append(f"=== ERROR ANALYSIS FOR TASK {task_id} ===\n")
            
            # Get programmatic details and task data sequentially for proper LangSmith tracing
            programmatic_details = TOOLS["grep"].invoke({
                "pattern": "programmatic_details",
                "benchmark_run_id": benchmark_run_id,
                "file_type": FileType.DATA,
                "task_id": task_id
            })
            
            task_data = TOOLS["read_file"].invoke({
                "directory": benchmark_run_id,
                "file_type": FileType.DATA,
                "task_id": task_id
            })
            
            analysis_results.append(f"PROGRAMMATIC DETAILS (LEAD):\n{programmatic_details}\n")
            analysis_results.append(f"TASK DATA:\n{task_data}\n")
            
            # Use programmatic_details to understand what went wrong and generate targeted search terms
            search_strategy = self.llm.invoke(SEARCH_STRATEGY_PROMPT.format(programmatic_details=programmatic_details))
            
            # Parse the search terms from the LLM response
            search_terms = []
            if search_strategy and hasattr(search_strategy, 'content'):
                search_terms = [term.strip() for term in search_strategy.content.strip().split('\n') if term.strip()]
            
            analysis_results.append(f"SEARCH STRATEGY:\n{search_strategy.content}\n")
            
            # Now conduct targeted searches in parallel based on the programmatic details
            analysis_results.append("=== EVIDENCE GATHERING ===")
            evidence_found = []
            
            # Run grep searches sequentially for proper LangSmith tracing
            grep_results = {}
            for search_term in search_terms:
                try:
                    result = TOOLS["grep"].invoke({
                        "pattern": search_term,
                        "benchmark_run_id": benchmark_run_id,
                        "file_type": FileType.DATA,
                        "task_id": task_id
                    })
                    grep_results[search_term] = result
                except Exception as e:
                    grep_results[search_term] = f"Error searching '{search_term}': {str(e)}"
            
            for search_term in search_terms:
                evidence = grep_results.get(search_term, "No result")
                if evidence and "No matches found" not in evidence and "Error searching" not in evidence:
                    evidence_found.append(f"Evidence for '{search_term}': {evidence}")
                    analysis_results.append(f"✓ Found evidence for '{search_term}': {evidence}")
                else:
                    analysis_results.append(f"✗ No evidence found for '{search_term}'")
            
            analysis_results.append("=== END EVIDENCE GATHERING ===\n")
            
            # Now conduct the detective analysis using both programmatic details and evidence
            # Run analysis tasks sequentially for proper LangSmith tracing
            detective_analysis = self.llm.invoke(DETECTIVE_ANALYSIS_PROMPT.format(
                programmatic_details=programmatic_details,
                evidence_found=chr(10).join(evidence_found) if evidence_found else "No specific evidence found"
            ))
            
            analysis_results.append(f"DETECTIVE ANALYSIS:\n{detective_analysis.content}\n")
            
            error_analysis = "\n".join(analysis_results)
            
        except Exception as e:
            error_analysis = f"Error in error analysis: {str(e)}"
        
        # Store error analysis results in context for finalizer agent to use
        state["context"]["error_analysis"] = error_analysis
        state["current_agent"] = "finalizer_agent"
        return state
    
    def _finalizer_agent(self, state: ReportAgentState) -> ReportAgentState:
        """Finalizer agent - polishes and finalizes the report using tools."""
        
        instruction = state["context"]["instruction"]
        report_content = state["report_content"] or ""
        report_plan = state["report_plan"] or ""
        output_mode = state["context"]["output_mode"]
        benchmark_run_id = state["context"].get("benchmark_run_id", "unknown_benchmark")
        command_type = state["context"].get("command_type", "query")
        # Get detective analysis and programmatic_details for benchmark-task commands
        detective_analysis = ""
        programmatic_details = ""
        summary_data = ""
        
        if command_type == "summary":
            try:
                # Get data.json file for summary analysis
                summary_data = TOOLS["read_file"].invoke({
                    "directory": benchmark_run_id,
                    "file_type": FileType.DATA
                })
            except Exception as e:
                summary_data = f"Error reading data.json: {str(e)}"
        elif command_type == "benchmark-task":
            try:
                task_id = state["context"].get("task_id", "unknown_task")
                
                # Get programmatic_details
                programmatic_details = TOOLS["grep"].invoke({
                    "pattern": "programmatic_details",
                    "benchmark_run_id": benchmark_run_id,
                    "file_type": FileType.DATA,
                    "task_id": task_id
                })
                
                # Get detective analysis from error analysis results
                error_analysis = state["context"].get("error_analysis", "")
                if error_analysis and "DETECTIVE ANALYSIS:" in error_analysis:
                    # Extract just the detective analysis section
                    detective_start = error_analysis.find("DETECTIVE ANALYSIS:")
                    if detective_start != -1:
                        detective_analysis = error_analysis[detective_start:].strip()
                
            except Exception as e:
                programmatic_details = f"Error getting programmatic details: {str(e)}"
                detective_analysis = f"Error getting detective analysis: {str(e)}"
        
        print(f"Report content: {report_content}")
        print(f"Report plan: {report_plan}")
        print(f"Detective analysis: {detective_analysis[:200]}...")
        print(f"Programmatic details: {programmatic_details[:200]}...")
        
        # If no report_content, use report_plan as the content
        if not report_content and report_plan:
            report_content = report_plan
        
        # Select appropriate finalizer prompt based on command type
        if command_type == "summary":
            prompt = REPORT_FINALIZER_SUMMARY_PROMPT
        elif command_type == "benchmark-task":
            prompt = REPORT_FINALIZER_BENCHMARK_TASK_PROMPT
        else:  # query or default
            prompt = REPORT_FINALIZER_QUERY_PROMPT
        
        # Use tools to save the report if needed
        try:
            # Save the report to a file using the write_file tool
            save_result = TOOLS["write_file"].invoke({
                "content": report_content,
                "directory": benchmark_run_id,
                "file_type": FileType.REPORT
            })
            state["messages"].append(AIMessage(content=f"Report saved: {save_result}"))
        except Exception as e:
            state["messages"].append(AIMessage(content=f"Error saving report: {str(e)}"))
        
        # Build additional context for the finalizer
        additional_context = ""
        if command_type == "summary":
            if summary_data:
                additional_context += f"\n\nSummary Analysis Data (data.json):\n{summary_data}\n"
        elif command_type == "benchmark-task":
            if detective_analysis:
                additional_context += f"\n\nDetective Analysis:\n{detective_analysis}\n"
            if programmatic_details:
                additional_context += f"\n\nProgrammatic Details:\n{programmatic_details}\n"
        
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=f"""Finalize this report:

{report_content}

Original instruction: {instruction}
Output requirements: {output_mode}{additional_context}""")
        ]
        
        response = self.llm.invoke(messages)
        state["report_content"] = response.content
        state["messages"].append(response)
        
        return state
    
    def process(self, instruction: str, research_files: List[str], 
                output_mode: Dict[str, str], benchmark_run_id: str = "unknown_benchmark", task_id: str = "unknown_task", command_type: str = "query") -> str:
        """
        Process a report generation request through the report agent loop.
        
        Args:
            instruction: The report generation instruction
            research_files: List of research files to use for report generation
            output_mode: Output format specification
            benchmark_run_id: The benchmark run ID for organizing files
            task_id: The task ID for task-specific analysis
            command_type: The type of command ("summary", "benchmark-task", or "query")
        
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
                    "command_type": command_type,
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
            
            return result
            
        except Exception as e:
            logger.error(f"Error in report generation: {e}")
            return f"Error generating report: {str(e)}"