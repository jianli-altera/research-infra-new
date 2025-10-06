#!/usr/bin/env python3
"""
Modal Ocean Agent - Multi-agent system for research and report generation.

This module implements a research and report generation system using LangGraph's
multi-agent workflow with proper handoffs between agents.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Any, Optional, TypedDict, Annotated
from pathlib import Path

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import ToolNode
from langgraph.graph.message import add_messages

# Import the agent loops
from fundamental_ocean.analyze.research_agent_loop import ResearchAgentLoop
from fundamental_ocean.analyze.report_agent_loop import ReportGenerationAgentLoop

logger = logging.getLogger(__name__)


class OceanAgentState(TypedDict):
    """State for the Ocean Agent system."""
    messages: Annotated[List[BaseMessage], add_messages]
    instruction: str
    benchmark_run_id: str
    research_findings: List[str]
    report_content: str
    current_phase: str  # "research" or "report"
    final_output: Optional[str]


class ModalOceanAgent:
    """
    Main orchestrator for the Ocean Agent system.
    
    This implements a proper multi-agent LangGraph workflow with:
    1. Research Phase: InitialPlanAgent → ActorAgent → CodingAgent → UpdatePlanAgent
    2. Report Phase: ReportPlannerAgent → ReportSectionWriterAgent → ReportFinalizerAgent
    """
    
    def __init__(self, model_name: str = "claude-sonnet-4-5-20250929"):
        self.model_name = model_name
        
        # Initialize the agent loops
        self.research_loop = ResearchAgentLoop(model_name)
        self.report_loop = ReportGenerationAgentLoop(model_name)
        
        # Build the main workflow graph
        self.graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
        """Build the main LangGraph workflow for the Ocean Agent system."""
        workflow = StateGraph(OceanAgentState)
        
        # Add nodes for the main workflow
        workflow.add_node("research_phase", self._research_phase)
        workflow.add_node("report_phase", self._report_phase)
        workflow.add_node("finalize", self._finalize_output)
        
        # Define the workflow edges
        workflow.set_entry_point("research_phase")
        
        # Research phase always goes to report phase
        workflow.add_edge("research_phase", "report_phase")
        
        # Report phase always goes to finalize
        workflow.add_edge("report_phase", "finalize")
        
        # Finalize always ends
        workflow.add_edge("finalize", END)
        
        # Compile the workflow
        return workflow.compile(checkpointer=MemorySaver())
    
    def _research_phase(self, state: OceanAgentState) -> OceanAgentState:
        """Execute the research agent loop."""
        try:
            logger.info("Starting research phase...")
            
            # Get benchmark_run_id from state or use default
            benchmark_run_id = state.get("benchmark_run_id", "unknown_benchmark")
            
            # Execute the research loop
            research_result = self.research_loop.process(
                instruction=state["instruction"],
                research_files=[],
                benchmark_run_id=benchmark_run_id
            )
            
            # Update state with research findings
            state["research_findings"] = research_result.get("findings", [])
            state["current_phase"] = "research"
            
            logger.info(f"Research phase completed with {len(state['research_findings'])} findings")
            return state
            
        except Exception as e:
            logger.error(f"Error in research phase: {e}")
            state["research_findings"] = [f"Research failed: {str(e)}"]
            return state
    
    def _report_phase(self, state: OceanAgentState) -> OceanAgentState:
        """Execute the report generation phase."""
        try:
            logger.info("Starting report generation phase...")
            
            # Define output mode for summary generation
            output_mode = {
                "description": "Generate a comprehensive summary with Executive Summary, Key Findings, Analysis, and Recommendations",
                "format": "markdown",
                "sections": ["Executive Summary", "Key Findings", "Analysis", "Recommendations"]
            }
            
            # Execute the report loop
            report_result = self.report_loop.process(
                instruction=state["instruction"],
                research_files=[],
                output_mode=output_mode,
                benchmark_run_id=state["benchmark_run_id"]
            )
            
            # Update state with report content
            state["report_content"] = report_result
            state["current_phase"] = "report"
            
            logger.info("Report generation phase completed")
            return state
            
        except Exception as e:
            logger.error(f"Error in report phase: {e}")
            state["report_content"] = f"Report generation failed: {str(e)}"
            return state
    
    def _finalize_output(self, state: OceanAgentState) -> OceanAgentState:
        """Finalize and return the output."""
        try:
            # Use report content if available, otherwise use research findings
            if state.get("report_content"):
                final_content = state["report_content"]
            elif state["research_findings"]:
                final_content = "\n\n".join(state["research_findings"])
            else:
                final_content = "No output generated."
            
            # Add final message
            state["messages"].append(AIMessage(content=final_content))
            state["final_output"] = final_content
            
            logger.info("Output finalized successfully")
            return state
            
        except Exception as e:
            logger.error(f"Error in finalize phase: {e}")
            state["messages"].append(AIMessage(content=f"Finalization failed: {str(e)}"))
            state["final_output"] = f"Error: {str(e)}"
            return state
    
    def process(self, instruction: str, research_files: List[str] = None, 
                output_mode: Optional[Dict[str, str]] = None, benchmark_run_id: str = "unknown_benchmark") -> str:
        """
        Process a research instruction through the agent system.
        
        Args:
            instruction: The research instruction or query
            research_files: List of files to analyze (optional)
            output_mode: Output format specification (optional)
            benchmark_run_id: The benchmark run ID for organizing files
        
        Returns:
            The final research output or report
        """
        try:
            # Create initial state
            initial_state = {
                "messages": [HumanMessage(content=instruction)],
                "instruction": instruction,
                "benchmark_run_id": benchmark_run_id,
                "research_findings": [],
                "report_content": "",
                "current_phase": "research",
                "final_output": None
            }
            
            # Create config with thread_id for the checkpointer
            config = {"configurable": {"thread_id": "ocean_agent_session"}}
            
            # Execute the workflow
            result = self.graph.invoke(initial_state, config=config)
            
            # Return the final output
            return result.get("final_output", "No output generated.")
            
        except Exception as e:
            logger.error(f"Error processing instruction: {e}")
            return f"Error: {str(e)}"
    
    def research_only(self, instruction: str, research_files: List[str] = None) -> str:
        """Execute only the research phase."""
        try:
            research_result = self.research_loop.process(instruction, research_files or [])
            findings = research_result.get("findings", [])
            return "\n\n".join(findings) if findings else "No research findings generated."
        except Exception as e:
            logger.error(f"Error in research-only mode: {e}")
            return f"Error: {str(e)}"
    
    def generate_report(self, instruction: str, research_files: List[str], 
                       output_mode: Dict[str, str]) -> str:
        """Execute the full pipeline: research + report generation."""
        return self.process(instruction, research_files, output_mode)
    
    def chat(self, user_input: str, benchmark_run_id: str) -> str:
        """Handle chat interactions with the agent."""
        instruction = f"Benchmark run {benchmark_run_id}: {user_input}"
        return self.process(instruction, benchmark_run_id=benchmark_run_id)