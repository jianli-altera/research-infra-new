#!/usr/bin/env python3
"""
Kraken Agent - Multi-agent system that runs on Modal for research and report generation.

This module implements a research and report generation system using LangGraph's
multi-agent workflow with proper handoffs between agents, running on Modal.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional, TypedDict, Annotated
import traceback
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langchain_anthropic import ChatAnthropic
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph.message import add_messages
from langsmith import traceable

# Import the agent loops
from fundamental_ocean.analyze.research_agent_loop import ResearchAgentLoop
from fundamental_ocean.analyze.report_agent_loop import ReportGenerationAgentLoop

logger = logging.getLogger(__name__)


class KrakenAgentState(TypedDict):
    """State for the Kraken Agent system."""

    messages: Annotated[List[BaseMessage], add_messages]
    instruction: str
    benchmark_run_id: str
    task_id: str
    research_findings: List[str]
    report_content: str
    current_phase: str  # "research" or "report"
    final_output: Optional[str]


class KrakenAgent:
    """
    Main orchestrator for the Kraken Agent system.

    This implements a proper multi-agent LangGraph workflow with:
    1. Research Phase: InitialPlanAgent → ActorAgent → CodingAgent → UpdatePlanAgent
    2. Report Phase: ReportPlannerAgent → ReportSectionWriterAgent → ReportFinalizerAgent
    """

    def __init__(self, model_name: str = "claude-sonnet-4-5-20250929"):
        """Initialize the Kraken Agent system."""
        self.model_name = model_name
        self.llm = ChatAnthropic(
            model=model_name,
            temperature=0.1,
            max_tokens=64000,  # Increased for comprehensive analysis
        )

        # Setup LangSmith tracing
        self._setup_langsmith_tracing()

        # Initialize the agent loops
        self.research_loop = ResearchAgentLoop(model_name)
        self.report_loop = ReportGenerationAgentLoop(model_name)

        # Build the main workflow graph
        self.graph = self._build_graph()

    def _setup_langsmith_tracing(self):
        """Setup LangSmith tracing for the agent system."""
        try:
            from langsmith import Client

            # Initialize LangSmith client
            self.langsmith_client = Client()
            logger.info("LangSmith tracing initialized successfully")
        except Exception as e:
            logger.warning(f"LangSmith tracing setup failed: {e}")
            self.langsmith_client = None

    def _build_graph(self) -> StateGraph:
        """Build the main LangGraph workflow for the Kraken Agent system."""
        workflow = StateGraph(KrakenAgentState)

        # Add nodes for the main workflow
        workflow.add_node("research_phase", self._research_phase)
        workflow.add_node("report_phase", self._report_phase)

        # Define the workflow edges
        workflow.set_entry_point("research_phase")

        # Research phase always goes to report phase
        workflow.add_edge("research_phase", "report_phase")

        # Report phase ends (finalizer is handled in report agent loop)
        workflow.add_edge("report_phase", END)

        # Compile the workflow
        return workflow.compile(checkpointer=MemorySaver())

    @traceable(name="Research Phase", run_type="chain")
    def _research_phase(self, state: KrakenAgentState) -> KrakenAgentState:
        """Execute the research agent loop."""
        try:
            logger.info("Starting research phase...")

            # Get benchmark_run_id from state or use default
            benchmark_run_id = state.get("benchmark_run_id", "unknown_benchmark")

            # Execute the research loop
            research_result = self.research_loop.process(
                instruction=state["instruction"],
                research_files=[],
                benchmark_run_id=benchmark_run_id,
                task_id=state.get("task_id"),
            )

            # Update state with research findings
            state["research_findings"] = research_result.get("findings", [])
            state["current_phase"] = "research"

            logger.info(
                f"Research phase completed with {len(state['research_findings'])} findings"
            )
            return state

        except Exception as e:
            logger.error(f"Error in research phase: {traceback.format_exc()}")
            state["research_findings"] = [f"Research failed: {str(e)}"]
            return state

    @traceable(name="Report Phase", run_type="chain")
    def _report_phase(self, state: KrakenAgentState) -> KrakenAgentState:
        """Execute the report generation phase."""
        try:
            logger.info("Starting report generation phase...")

            # Define output mode for summary generation - specific sections only
            output_mode = {
                "description": "Analyze the benchmark run {benchmark_run_id} and provide a report with ONLY these sections: 1) Executive Summary, 2) Key Findings (Finding 1: issue, impact, technical details; Finding 2), 3) Task Context (test ID, benchmark run, model, timestamp, category, verification status). Do not include any other sections.",
                "format": "markdown",
                "sections": ["executive_summary", "key_findings", "task_context"],
                "max_length": 2000,
                "focus": "concise",
                "strict_sections": True
            }

            # Execute the report generation loop
            report_result = self.report_loop.process(
                instruction=state["instruction"],
                benchmark_run_id=state["benchmark_run_id"],
                task_id=state["task_id"],
                output_mode=output_mode,
                research_files=[]
            )

            # Update state with report content
            state["report_content"] = report_result.get("report_content", "Report generation failed")
            state["current_phase"] = "report"

            logger.info("Report generation phase completed")
            return state

        except Exception as e:
            logger.error(f"Error in report phase: {traceback.format_exc()}")
            state["report_content"] = f"Report generation failed: {str(e)}"
            return state


    @traceable(name="Summary Analysis Workflow", run_type="chain")
    def _run_summary_analysis(self, benchmark_run_id: str) -> str:
        """Run SQL templates deterministically and save results."""
        try:
            from fundamental_ocean.analyze.constants import SQL_TEMPLATES
            from fundamental_ocean.analyze.agent_tools import TOOLS
            
            all_results = []
            
            import_result = TOOLS["run_code"].invoke({
                "code": "from fundamental_ocean.core.ocean import Ocean"
            })
                
            # Create Ocean instance
            ocean_result = TOOLS["run_code"].invoke({
                "code": "ocean = Ocean()"
            })

            for template_name, template_query in SQL_TEMPLATES.items():
                # Format the query with benchmark_run_id
                formatted_query = template_query.format(benchmark_run_id=benchmark_run_id)
                
                # Execute the SQL query
                sql_result = TOOLS["run_code"].invoke({
                    "code": f"ocean.db.execute({formatted_query.replace(chr(10), ' ')!r})"
                })
                
                # Store result for this template
                template_result = {
                    "template_name": template_name,
                    "query": formatted_query,
                    "result": sql_result
                }
                all_results.append(template_result)
                
            # Create comprehensive content with all results
            content = f"""

            **Benchmark Run ID:** `{benchmark_run_id}`
            **Analysis Timestamp:** {__import__('datetime').datetime.now().isoformat()}
            **Total Templates Executed:** {len(SQL_TEMPLATES)}

            """
            
            for i, result in enumerate(all_results, 1):
                content += f"""## {i}. {result['template_name'].replace('_', ' ').title()}

            **Results:**
            ```
            {result['result']}
            ```

            ---

            """
                
            save_result = TOOLS["write_file"].invoke({
                "content": content,
                "directory": benchmark_run_id,
                "file_type": "data"
            })
            
            return f"Benchmark summary analysis completed with {len(SQL_TEMPLATES)} templates: {save_result}"
            
        except Exception as e:
            return f"Error running SQL templates: {str(e)}"

    @traceable(name="Per-Task Analysis Workflow", run_type="chain")
    def _run_per_task_analysis(self, benchmark_run_id: str, task_id: str) -> str:
        """Run task-specific analysis templates for detailed task analysis."""
        try:
            from fundamental_ocean.analyze.agent_tools import TOOLS
            
            logger.info(f"Running task analysis for task_id: {task_id}, benchmark_run_id: {benchmark_run_id}")
            
            import_result = TOOLS["run_code"].invoke({
                "code": "from fundamental_ocean.core.ocean import Ocean"
            })
                
            # Create Ocean instance
            ocean_result = TOOLS["run_code"].invoke({
                "code": "ocean = Ocean()"
            })

            # Query executions for the specific task
            executions = TOOLS["run_code"].invoke({
                "code": f"ocean.executions.query(benchmark_run_id='{benchmark_run_id}', task_id='{task_id}')"
            })

            logger.info(f"Executions: {executions}")
            
            save_result = TOOLS["write_file"].invoke({
                "content": executions,
                "directory": benchmark_run_id,
                "file_type": "data",
                "task_id": task_id
            })

            return f"Task analysis completed for task {task_id}: {save_result}"
            
        except Exception as e:
            return f"Error running task analysis templates: {str(e)}"

    @traceable(name="Analysis Report Generation Workflow", run_type="chain")
    def _generate_analysis_report(self, instruction: str, benchmark_run_id: str, analysis_type: str, analysis_result: str, task_id: str = None) -> str:
        """Generate a report using the report agent after analysis is complete."""
        try:
            # Define output mode for analysis report generation - specific sections only
            output_mode = {
                "description": f"Generate a report for {analysis_type} analysis of benchmark run {benchmark_run_id} with ONLY these sections: 1) Executive Summary, 2) Key Findings (Finding 1: issue, impact, technical details; Finding 2), 3) Task Context (test ID, benchmark run, model, timestamp, category, verification status). Do not include any other sections.",
                "format": "markdown",
                "sections": ["executive_summary", "key_findings", "task_context"],
                "max_length": 2000,
                "focus": "concise",
                "strict_sections": True
            }
            
            # Create research files list (the analysis files that were generated)
            research_files = []
            if analysis_type == "summary":
                # For summary analysis, use the summary file
                research_files = ["benchmark_summary_analysis.md"]
            elif analysis_type == "task" and task_id:
                # For task analysis, prioritize the task file
                research_files = [f"task_analysis_{task_id}.md"]
            
            
            # Execute the report generation loop
            report_result = self.report_loop.process(
                instruction=instruction,
                benchmark_run_id=benchmark_run_id,
                task_id=task_id,
                output_mode=output_mode,
                research_files=research_files
            )
            
            return report_result
            
        except Exception as e:
            logger.error(f"Error generating analysis report: {e}")
            return f"Error generating report: {str(e)}"

    @traceable(name="Kraken Command Processing", run_type="chain")
    def process_with_command(self, instruction: str, command: str = "research", benchmark_run_id: str = "unknown_benchmark", task_id: str = "unknown_task") -> str:
        """
        Process with command routing - handles analyze/benchmark-task commands directly, 
        then routes to report agent. For other commands, routes to research agent.
        """
        try:
            if command == "analyze":
                # Run summary analysis directly, then go to report
                logger.info("Running summary analysis - SQL_TEMPLATES")
                analysis_result = self._run_summary_analysis(benchmark_run_id)
                
                # After analysis, generate report
                logger.info("Generating report for summary analysis")
                report_result = self._generate_analysis_report(instruction, benchmark_run_id, "summary", analysis_result, task_id)
                return report_result
                
            elif command == "benchmark-task":
                # Run task-specific analysis directly, then go to report
                logger.info("Running task analysis - task-specific analysis")
                analysis_result = self._run_per_task_analysis(benchmark_run_id, task_id)
                
                # After analysis, generate report
                logger.info("Generating report for task analysis")
                report_result = self._generate_analysis_report(instruction, benchmark_run_id, "task", analysis_result, task_id)
                return report_result
                
            else:
                # Route to unified LangGraph workflow for research commands
                logger.info(f"Routing to LangGraph workflow for command: {command}")
                return self._execute_langgraph_workflow(instruction, command, benchmark_run_id, task_id)
                
        except Exception as e:
            logger.error(f"Error in process_with_command: {e}")
            return f"Error: {str(e)}"

    @traceable(name="Kraken LangGraph Workflow", run_type="chain")
    def _execute_langgraph_workflow(self, instruction: str, command: str, benchmark_run_id: str, task_id: str) -> str:
        """Execute the full LangGraph workflow for research commands."""
        try:
            # Initialize state for the workflow
            initial_state = {
                "messages": [],
                "instruction": instruction,
                "benchmark_run_id": benchmark_run_id,
                "task_id": task_id,
                "research_findings": [],
                "report_content": "",
                "current_phase": "research",
                "final_output": None
            }
            
            # Execute the full workflow
            final_state = self.graph.invoke(initial_state)
            
            # Return the final output
            return final_state.get("final_output", "Workflow completed")
            
        except Exception as e:
            logger.error(f"Error in LangGraph workflow: {e}")
            return f"Error: {str(e)}"

    def summary_process(self, instruction: str, benchmark_run_id: str) -> str:
        """Process a summary analysis (runs deterministic SQL templates)."""
        return self.process_with_command(instruction, "analyze", benchmark_run_id)

    def task_process(self, instruction: str, benchmark_run_id: str, task_id: str) -> str:
        """Process a task-specific analysis."""
        return self.process_with_command(instruction, "benchmark-task", benchmark_run_id, task_id)
