#!/usr/bin/env python3
"""
Modal Ocean Agent - Multi-agent system for research and report generation.

This module implements the two-agent loop architecture from agent_definitions.py
but adapted for LangGraph and Modal execution. It consists of:
1. Research Agent Loop - for conducting research tasks
2. Report Agent Loop - for generating structured reports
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

# Import existing agents
from fundamental_ocean.analyze.research_agent_loop import (
    ResearchAgentLoop, 
    ResearchContext,
    ResearchAgentState
)
from fundamental_ocean.analyze.report_agent_loop import (
    ReportGenerationAgentLoop,
    ReportContext,
    ReportAgentState
)

logger = logging.getLogger(__name__)


class OceanAgentContext(TypedDict):
    """Context for the overall Ocean Agent system."""
    instruction: str
    research_files: List[str]
    research_findings: List[str]
    report_sections: List[Dict[str, Any]]
    output_mode: Optional[Dict[str, str]]
    current_phase: str  # "research" or "report"


class OceanAgentState(TypedDict):
    """State for the Ocean Agent system."""
    messages: Annotated[List[BaseMessage], add_messages]
    context: OceanAgentContext
    research_state: Optional[ResearchAgentState]
    report_state: Optional[ReportAgentState]
    current_agent: str
    final_output: Optional[str]


class ModalOceanAgent:
    """
    Main orchestrator for the Ocean Agent system with two agent loops.
    
    This follows the architecture from agent_definitions.py but adapted for LangGraph:
    1. Research Loop: InitialPlanAgent -> ActorAgent -> CodingAgent -> UpdatePlanAgent
    2. Report Loop: ReportPlannerAgent -> ReportSectionWriterAgent -> ReportEditorAgent -> ConciseOutputAgent
    """
    
    def __init__(self, model_name: str = "claude-sonnet-4-5-20250929"):
        self.model_name = model_name
        
        # Initialize the two agent loops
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
        
        # Research phase can transition to report phase or end
        workflow.add_conditional_edges(
            "research_phase",
            self._should_continue_to_report,
            {
                "report": "report_phase",
                "end": "finalize"
            }
        )
        
        # Report phase always goes to finalize
        workflow.add_edge("report_phase", "finalize")
        
        # Finalize always ends
        workflow.add_edge("finalize", END)
        
        # Compile the workflow
        return workflow.compile(checkpointer=MemorySaver())
    
    def _research_phase(self, state: OceanAgentState) -> OceanAgentState:
        """Execute the research agent loop."""
        try:
            # Extract research context
            research_context = ResearchContext(
                instruction=state["context"]["instruction"],
                old_plan=None,
                research_files=state["context"]["research_files"],
                current_findings=state["context"]["research_findings"],
                research_artifacts={}
            )
            
            # Create research state
            research_state = ResearchAgentState(
                messages=state["messages"],
                context=research_context,
                current_agent="initial_plan",
                research_plan=None,
                findings=[]
            )
            
            # Execute research loop
            # TODO: Implement research execution logic
            # This should run the research_loop.graph with the research_state
            
            # Update the main state with research results
            state["research_state"] = research_state
            state["context"]["research_findings"] = research_state["findings"]
            state["current_agent"] = "research_complete"
            
            return state
            
        except Exception as e:
            logger.error(f"Error in research phase: {e}")
            state["messages"].append(AIMessage(content=f"Research phase failed: {str(e)}"))
            return state
    
    def _report_phase(self, state: OceanAgentState) -> OceanAgentState:
        """Execute the report generation agent loop."""
        try:
            # Extract report context
            report_context = ReportContext(
                instruction=state["context"]["instruction"],
                output_mode=state["context"].get("output_mode", {}),
                research_files=state["context"]["research_files"],
                report_sections=state["context"]["report_sections"],
                current_section=None
            )
            
            # Create report state
            report_state = ReportAgentState(
                messages=state["messages"],
                context=report_context,
                current_agent="planner",
                report_plan=None,
                report_content="",
                current_section=None
            )
            
            # Execute report loop
            # TODO: Implement report execution logic
            # This should run the report_loop.graph with the report_state
            
            # Update the main state with report results
            state["report_state"] = report_state
            state["final_output"] = report_state["report_content"]
            state["current_agent"] = "report_complete"
            
            return state
            
        except Exception as e:
            logger.error(f"Error in report phase: {e}")
            state["messages"].append(AIMessage(content=f"Report phase failed: {str(e)}"))
            return state
    
    def _finalize_output(self, state: OceanAgentState) -> OceanAgentState:
        """Finalize and return the output."""
        try:
            # If we have a final output from report phase, use it
            if state.get("final_output"):
                final_content = state["final_output"]
            # Otherwise, use research findings
            elif state["context"]["research_findings"]:
                final_content = "\n\n".join(state["context"]["research_findings"])
            else:
                final_content = "No output generated."
            
            # Add final message
            state["messages"].append(AIMessage(content=final_content))
            state["final_output"] = final_content
            
            return state
            
        except Exception as e:
            logger.error(f"Error in finalize phase: {e}")
            state["messages"].append(AIMessage(content=f"Finalization failed: {str(e)}"))
            return state
    
    def _should_continue_to_report(self, state: OceanAgentState) -> str:
        """Determine whether to continue to report phase or end."""
        # Check if we have research findings and if report generation is requested
        has_findings = bool(state["context"]["research_findings"])
        needs_report = state["context"].get("output_mode") is not None
        
        if has_findings and needs_report:
            return "report"
        else:
            return "end"
    
    def process(self, instruction: str, research_files: List[str] = None, 
                output_mode: Optional[Dict[str, str]] = None) -> str:
        """
        Process a research instruction through the two-agent loop system.
        
        Args:
            instruction: The research instruction or query
            research_files: List of files to analyze (optional)
            output_mode: Output format specification (optional)
        
        Returns:
            The final research output or report
        """
        # Initialize context
        context = OceanAgentContext(
            instruction=instruction,
            research_files=research_files or [],
            research_findings=[],
            report_sections=[],
            output_mode=output_mode,
            current_phase="research"
        )
        
        # Initialize state
        initial_state = OceanAgentState(
            messages=[HumanMessage(content=instruction)],
            context=context,
            research_state=None,
            report_state=None,
            current_agent="initial_plan",
            final_output=None
        )
        
        # Execute the workflow
        try:
            result = self.graph.invoke(initial_state)
            return result.get("final_output", "No output generated.")
        except Exception as e:
            logger.error(f"Error processing instruction: {e}")
            return f"Error processing instruction: {str(e)}"
    
    def research_only(self, instruction: str, research_files: List[str] = None) -> str:
        """Execute only the research phase."""
        return self.process(instruction, research_files, output_mode=None)
    
    def generate_report(self, instruction: str, research_files: List[str], 
                       output_mode: Dict[str, str]) -> str:
        """Execute the full pipeline: research + report generation."""
        return self.process(instruction, research_files, output_mode)


# TODO: Add tool definitions for the Ocean Agent system
# TODO: Add dynamic prompt generation functions
# TODO: Add agent handoff logic between research and report phases
# TODO: Add file system integration for research files
# TODO: Add Modal-specific optimizations
# TODO: Add error handling and recovery mechanisms
# TODO: Add progress tracking and logging
