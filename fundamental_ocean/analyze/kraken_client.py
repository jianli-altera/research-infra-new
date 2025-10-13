#!/usr/bin/env python3
"""
Kraken Agent Client - Local client interface for calling Modal-deployed Kraken Agent.

This module provides a local client interface that connects to the Modal-deployed
Kraken Agent system, allowing local code to trigger analysis and report generation
on Modal's cloud infrastructure.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional
import modal
from langsmith import traceable
from fundamental_ocean.core.ocean import Ocean

# Create global ocean instance
ocean = Ocean()

logger = logging.getLogger(__name__)


class KrakenAgentClient:
    """
    Local client interface for calling the Modal-deployed Kraken Agent system.

    This client provides a simple interface for local code to trigger analysis
    and report generation on Modal's cloud infrastructure without needing to
    manage the complex agent orchestration locally.
    """

    def __init__(self, model_name: str = "claude-sonnet-4-5-20250929"):
        """Initialize the Kraken Agent Client."""
        self.model_name = model_name

    @traceable(name="Kraken Client Process", run_type="chain")
    def process(
        self,
        instruction: str,
        command: str = "research",
        research_files: List[str] = None,
        output_mode: Optional[Dict[str, str]] = None,
        benchmark_run_id: str = "unknown_benchmark",
        task_id: Optional[str] = None,
    ) -> str:
        """
        Process a research instruction through the Modal-deployed agent system.

        Args:
            instruction: The research instruction or query
            command: The command type (analyze, benchmark-task, research)
            research_files: List of files to analyze (optional, not used in Modal version)
            output_mode: Output format specification (optional, not used in Modal version)
            benchmark_run_id: The benchmark run ID for organizing files
            task_id: Optional task ID for task-specific analysis

        Returns:
            The final research output or report
        """
        try:
            # Reference the deployed function using Modal's proper method
            # This connects to the deployed ocean-kraken app
            deployed_function = modal.Function.from_name("ocean-kraken", "run_analysis")

            # Call the deployed function with command routing
            call_args = {
                "instruction": instruction,
                "command": command,
                "benchmark_run_id": benchmark_run_id,
                "model_name": self.model_name,
            }
            if task_id is not None:
                call_args["task_id"] = task_id

            result = deployed_function.remote(**call_args)

            # Save the analysis result to the database
            ocean.analyses.upsert(result, benchmark_run_id=benchmark_run_id, task_id=task_id)

            return result

        except Exception as e:
            logger.error(f"Error calling deployed Modal Kraken Agent: {e}")
            if "not found" in str(e).lower() or "deployed" in str(e).lower():
                return "Error: Modal function not deployed. Please run 'modal deploy -m fundamental_ocean.analyze.modal_app' first."
            return f"Error: {str(e)}"

    @traceable(name="Kraken Client Summary Process", run_type="chain")
    def summary_process(self, instruction: str, benchmark_run_id: str) -> str:
        """Process a summary analysis (runs deterministic SQL templates)."""
        return self.process(instruction, "analyze", benchmark_run_id=benchmark_run_id)

    @traceable(name="Kraken Client Task Process", run_type="chain")
    def task_process(self, instruction: str, benchmark_run_id: str, task_id: str) -> str:
        """Process a task-specific analysis."""
        return self.process(instruction, "benchmark-task", benchmark_run_id=benchmark_run_id, task_id=task_id)
