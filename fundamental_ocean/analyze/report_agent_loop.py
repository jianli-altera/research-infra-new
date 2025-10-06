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
from langgraph.prebuilt import create_react_agent, ToolNode
from langgraph.graph.message import add_messages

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
    """Main orchestrator for the report generation agent loop using create_react_agent."""
    
    def __init__(self, model_name: str = "claude-sonnet-4-5-20250929"):
        self.model_name = model_name
        
        # Create the report generation agent using create_react_agent
        self.agent = create_react_agent(
            model=model_name,
            tools=[TOOLS["list_files"], TOOLS["read_file"]],
            prompt=self._get_report_prompt(),
            checkpointer=MemorySaver()
        )
    
    def _get_report_prompt(self) -> str:
        """Get the system prompt for the report generation agent."""
        return f"""You are a research report planner. Your primary goal is to create a logical report outline that comprehensively addresses the user's original query based on the provided research files.

Your process:
1. Review the user's original query (provided separately) to understand their core information need.
2. Examine the available research files using the list_files_tool. **IMPORTANT: Focus ONLY on files containing research content (e.g., web scrapes, summaries, analyses). IGNORE files related to the report generation process itself (e.g., previous planner outputs, structure files, draft reports).**
3. Propose a structured report outline with a clear TITLE and logical SECTIONs. The sections should break down the topic effectively to answer the user's query using the relevant research content files.
4. The structure should emerge from the synthesis of the query and the research data, not from predefined templates. Avoid generic sections unless they directly serve the query and data.
5. For each section, briefly describe its purpose and list the key relevant file sources. **Crucially, each section must be grounded in the available research; ensure the `FILES:` line lists at least one relevant research content file whenever applicable.**

Output Format Constraint:
Your output MUST strictly follow this exact text format:

TITLE: [Overall Report Title Relevant to the Query]

SECTION: [First Section Title]
[Brief description of this section's purpose and content focus]
FILES: [comma-separated list of relevant file names, or "none"]

SECTION: [Second Section Title]
[Brief description of this section's purpose and content focus]
FILES: [comma-separated list of relevant file names, or "none"]

[Repeat SECTION blocks as needed]

Ensure each SECTION block has a title, description, and FILES line. Use the exact keywords TITLE: and SECTION:."""
    
    def process(self, instruction: str, research_files: List[str], 
                output_mode: Dict[str, str]) -> str:
        """
        Process a report generation request through the report agent loop.
        
        Args:
            instruction: The report generation instruction
            research_files: List of research files to use for report generation
            output_mode: Output format specification
        
        Returns:
            The generated report content
        """
        try:
            # Create instruction for report generation
            report_instruction = f"""
Generate a comprehensive report based on the following instruction:
{instruction}

Output Requirements:
- Format: {output_mode.get('format', 'markdown')}
- Description: {output_mode.get('description', 'Comprehensive report with key findings and analysis')}
- Sections: {output_mode.get('sections', ['Executive Summary', 'Key Findings', 'Analysis', 'Recommendations'])}

Use the available research files to gather information and create a professional report.
"""
            
            # Create initial state
            initial_state = {
                "messages": [HumanMessage(content=report_instruction)],
                "instruction": instruction,
                "research_files": research_files,
                "output_mode": output_mode,
                "report_sections": [],
                "current_agent": "planner",
                "report_plan": None,
                "report_content": "",
                "current_section": None
            }
            
            # Execute the report generation agent
            result = self.agent.invoke(initial_state)
            
            # Extract the final report content from the last AI message
            if result.get("messages"):
                last_message = result["messages"][-1]
                if isinstance(last_message, AIMessage):
                    return last_message.content
            
            return "No report generated."
            
        except Exception as e:
            logger.error(f"Error in report generation: {e}")
            return f"Error generating report: {str(e)}"