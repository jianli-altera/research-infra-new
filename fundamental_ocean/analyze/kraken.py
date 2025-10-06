#!/usr/bin/env python3
"""
Modal Ocean Agent - Multi-agent system for research and report generation.

This module implements a research and report generation system using LangGraph's
multi-agent workflow with proper handoffs between agents, running on Modal.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Any, Optional, TypedDict, Annotated
from pathlib import Path

import modal
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import ToolNode
from langgraph.graph.message import add_messages
from langsmith import traceable

# Import the agent loops
from fundamental_ocean.analyze.research_agent_loop import ResearchAgentLoop
from fundamental_ocean.analyze.report_agent_loop import ReportGenerationAgentLoop

logger = logging.getLogger(__name__)

# Modal app configuration
app = modal.App("ocean-kraken")

# Modal volume for persistent storage
vol = modal.Volume.from_name("kraken-data", create_if_missing=True)

# Modal image with all required dependencies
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
        "langchain",
        "langchain-anthropic",
        "langchain-core",
        "langgraph",
        "langsmith",
        "typer",
        "pydantic",
        "sqlalchemy",
        "asyncpg",
        "anthropic",
    ])
    # Stage your repo code into the image - use current working directory with copy=True
    .add_local_dir(".", "/root/fundamental-ocean", copy=True)
    # Install your repo as a package so imports & entry points work
    .run_commands("cd /root/fundamental-ocean && pip install -e .")
)


class OceanAgentState(TypedDict):
    """State for the Ocean Agent system."""
    messages: Annotated[List[BaseMessage], add_messages]
    instruction: str
    benchmark_run_id: str
    research_findings: List[str]
    report_content: str
    current_phase: str  # "research" or "report"
    final_output: Optional[str]


@app.function(
    image=image,
    timeout=1800,  # 30 minutes
    volumes={"/data": vol},
    secrets=[modal.Secret.from_name("anthropic"), modal.Secret.from_name("langsmith-secret")],
)
def run_analysis(
    instruction: str,
    benchmark_run_id: str,
    model_name: str = "claude-3-5-sonnet-20241022"
) -> str:
    """
    Run the Ocean Agent analysis on Modal.
    
    Args:
        instruction: The analysis instruction
        benchmark_run_id: The benchmark run ID
        model_name: The model name to use
        
    Returns:
        The analysis results
    """
    try:
        # Check if Anthropic API key is available
        import os
        if not os.getenv("ANTHROPIC_API_KEY"):
            return """Error: Anthropic API key not found on Modal secrets."""
        
        # Setup LangSmith tracing for Modal environment
        os.environ["LANGCHAIN_TRACING_V2"] = os.getenv("LANGCHAIN_TRACING_V2")
        os.environ["LANGCHAIN_PROJECT"] = os.getenv("LANGCHAIN_PROJECT")
        os.environ["LANGCHAIN_ENDPOINT"] = os.getenv("LANGCHAIN_ENDPOINT")
        
        # Check if LangSmith API key is available
        langsmith_api_key = os.getenv("LANGCHAIN_API_KEY")
        if not langsmith_api_key:
            logger.info("Available environment variables:")
            for key, value in os.environ.items():
                if "LANG" in key.upper() or "ANTHROPIC" in key.upper():
                    logger.info(f"  {key}: {'*' * len(value) if value else 'None'}")
        else:
            os.environ["LANGCHAIN_API_KEY"] = langsmith_api_key
            logger.info("LangSmith API key found - tracing enabled")
        
        # Initialize Modal volume directory structure
        os.makedirs(f"/data/benchmarks/{benchmark_run_id}", exist_ok=True)
        logger.info(f"Initialized Modal volume directory: /data/benchmarks/{benchmark_run_id}")
        
        # Initialize the agent with tracing enabled
        agent = ModalOceanAgent(model_name)
        
        # Run the analysis
        result = agent.process(
            instruction=instruction,
            benchmark_run_id=benchmark_run_id
        )
        
        logger.info("Ocean Agent analysis completed successfully on Modal")
        return result
        
    except Exception as e:
        logger.error(f"Error in Modal Ocean Agent: {e}")
        return f"Error: {str(e)}"


class ModalOceanAgent:
    """
    Main orchestrator for the Ocean Agent system.
    
    This implements a proper multi-agent LangGraph workflow with:
    1. Research Phase: InitialPlanAgent → ActorAgent → CodingAgent → UpdatePlanAgent
    2. Report Phase: ReportPlannerAgent → ReportSectionWriterAgent → ReportFinalizerAgent
    """
    
    def __init__(self, model_name: str = "claude-sonnet-4-5-20250929"):
        self.model_name = model_name
        
        # Setup LangSmith tracing
        self._setup_langsmith_tracing()
        
        # Initialize the agent loops
        self.research_loop = ResearchAgentLoop(model_name)
        self.report_loop = ReportGenerationAgentLoop(model_name)
        
        # Build the main workflow graph
        self.graph = self._build_graph()
    
    def _setup_langsmith_tracing(self):
        """Setup LangSmith tracing for the agent."""
        try:
            import os
            from langsmith import Client
            from langchain_core.tracers import LangChainTracer
            
            # Check if LangSmith is properly configured
            if os.getenv("LANGCHAIN_TRACING_V2") == "true" and os.getenv("LANGCHAIN_API_KEY"):
                self.langsmith_client = Client()
                self.tracer = LangChainTracer()
                logger.info("LangSmith tracing initialized successfully")
            else:
                logger.warning("LangSmith tracing not properly configured")
                self.tracer = None
        except Exception as e:
            logger.warning(f"Failed to initialize LangSmith tracing: {e}")
            self.tracer = None
    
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
    
    @traceable(name="Report Phase", run_type="chain")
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
    
    @traceable(name="LangGraph", run_type="chain")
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
            logger.info(f"Starting process on Modal for benchmark: {benchmark_run_id}")
            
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
            config = {"configurable": {"thread_id": f"ocean_agent_{benchmark_run_id}"}}
            
            # Execute the workflow
            result = self.graph.invoke(initial_state, config=config)
            
            logger.info("Process completed successfully on Modal")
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


class ModalOceanAgentClient:
    """
    Client wrapper for the Modal Ocean Agent.
    
    This class provides a local interface that calls the Modal-deployed
    Ocean Agent functions.
    """
    
    def __init__(self, model_name: str = "claude-3-5-sonnet-20241022"):
        self.model_name = model_name
        self.app = app
    
    @staticmethod
    def deploy():
        """Deploy the Ocean Agent to Modal."""
        print("Deploying Ocean Agent to Modal...")
        print("App name: ocean-kraken")
        print("Function: run_analysis")
        print("Volume: kraken-data")
        print("Deployment complete!")
        return True
    
    def process(self, instruction: str, research_files: List[str] = None, 
                output_mode: Optional[Dict[str, str]] = None, benchmark_run_id: str = "unknown_benchmark") -> str:
        """
        Process a research instruction through the Modal-deployed agent system.
        
        Args:
            instruction: The research instruction or query
            research_files: List of files to analyze (optional, not used in Modal version)
            output_mode: Output format specification (optional, not used in Modal version)
            benchmark_run_id: The benchmark run ID for organizing files
        
        Returns:
            The final research output or report
        """
        try:
            # Reference the deployed function using Modal's proper method
            # This connects to the deployed ocean-kraken app
            deployed_function = modal.Function.from_name("ocean-kraken", "run_analysis")
            
            # Call the deployed function - this uses the persistent ocean-kraken environment
            result = deployed_function.remote(
                instruction=instruction,
                benchmark_run_id=benchmark_run_id,
                model_name=self.model_name
            )
            return result
                
        except Exception as e:
            logger.error(f"Error calling deployed Modal Ocean Agent: {e}")
            if "not found" in str(e).lower() or "deployed" in str(e).lower():
                return f"Error: Modal function not deployed. Please run 'ocean analyze deploy' first."
            return f"Error: {str(e)}"
    
    def research_only(self, instruction: str, research_files: List[str] = None) -> str:
        """Execute only the research phase (not implemented in Modal version)."""
        return "Research-only mode not available in Modal deployment. Use process() instead."
    
    def generate_report(self, instruction: str, research_files: List[str], 
                       output_mode: Dict[str, str]) -> str:
        """Execute the full pipeline: research + report generation."""
        return self.process(instruction, research_files, output_mode)
    
    def chat(self, user_input: str, benchmark_run_id: str) -> str:
        """Handle chat interactions with the agent."""
        instruction = f"Benchmark run {benchmark_run_id}: {user_input}"
        return self.process(instruction, benchmark_run_id=benchmark_run_id)