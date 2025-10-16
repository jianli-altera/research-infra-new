#!/usr/bin/env python3
"""
Kraken Agent Client - Local client interface for calling Modal-deployed Kraken Agent.

This module provides a local client interface that connects to the Modal-deployed
Kraken Agent system, allowing local code to trigger analysis and report generation
on Modal's cloud infrastructure.
"""

from __future__ import annotations

import logging
from typing import Optional

import requests
from langsmith import traceable

from fundamental_ocean.analyze.models import (
    KrakenAnalysisRequest,
    KrakenAnalysisResponse,
)
from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.migration.retrieve_benchmark_run import (
    retrieve_traces_for_benchmark,
)

logger = logging.getLogger(__name__)


class KrakenAgentClient:
    """
    Local client interface for calling the Modal-deployed Kraken Agent system.

    This client provides a simple interface for local code to trigger analysis
    and report generation on Modal's cloud infrastructure without needing to
    manage the complex agent orchestration locally.
    """

    def __init__(
        self, model_name: str = "claude-sonnet-4-5-20250929", endpoint_url: str = None
    ):
        """Initialize the Kraken Agent Client."""
        self.model_name = model_name
        self.endpoint_url = (
            endpoint_url or "https://fairies--ocean-kraken-run-analysis.modal.run"
        )
        self._ocean = None

    @property
    def ocean(self) -> Ocean:
        """Get or create Ocean instance (lazy loading)."""
        if self._ocean is None:
            self._ocean = Ocean()
        return self._ocean

    def close(self):
        """Close Ocean connection."""
        if self._ocean is not None:
            self._ocean.close()
            self._ocean = None

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()

    def __del__(self):
        """Destructor to ensure cleanup."""
        self.close()

    @traceable(name="Kraken Client Process", run_type="chain")
    def _process(
        self,
        instruction: str,
        command: str = "summary",
        benchmark_run_id: str = "unknown_benchmark",
        task_id: Optional[str] = None,
    ) -> str:
        """
        Process a research instruction through the Modal-deployed agent system.

        Args:
            instruction: The research instruction or query
            command: The command type (summary, benchmark-task)
            benchmark_run_id: The benchmark run ID for organizing files
            task_id: Optional task ID for task-specific analysis

        Returns:
            The final research output or report
        """
        try:
            # Create the request payload
            request_data = KrakenAnalysisRequest(
                instruction=instruction,
                command=command,
                benchmark_run_id=benchmark_run_id,
                task_id=task_id,
                model_name=self.model_name,
            )

            # Make HTTP POST request to the Modal endpoint with JSON body
            logger.info(f"Calling Kraken Agent endpoint: {self.endpoint_url}")
            response = requests.post(
                self.endpoint_url,
                json=request_data.model_dump(),  # Send as JSON body
                headers={"Content-Type": "application/json"},
                timeout=1800,  # 30 minutes timeout to match Modal function timeout
            )

            # Check if the request was successful
            response.raise_for_status()

            # Parse the response
            response_data = response.json()
            kraken_response = KrakenAnalysisResponse(**response_data)

            if not kraken_response.success:
                error_msg = f"Kraken Agent analysis failed: {kraken_response.error}"
                logger.error(error_msg)
                return error_msg

            result = kraken_response.result

            # Save the analysis result to the database
            self.ocean.analyses.upsert(
                result, benchmark_run_id=benchmark_run_id, task_id=task_id
            )

            return result

        except requests.exceptions.RequestException as e:
            logger.error(f"HTTP error calling Kraken Agent endpoint: {e}")
            return f"Error: Failed to connect to Kraken Agent endpoint - {str(e)}"
        except Exception as e:
            logger.error(f"Error calling deployed Modal Kraken Agent: {e}")
            return f"Error: {str(e)}"

    def _retrieve_traces_if_needed(self, benchmark_run_id: str):
        """Retrieve traces if needed."""
        # TODO: Remove after benchmark writes directly to Ocean DB
        benchmark_runs = self.ocean.executions.query(benchmark_run_id=benchmark_run_id)
        if not benchmark_runs or len(benchmark_runs) <= 1:
            # Import the benchmark run if it doesn't exist
            logger.info(f"Importing benchmark run {benchmark_run_id}")
            retrieve_traces_for_benchmark(benchmark_run_id)
            benchmark_runs = self.ocean.executions.query(
                benchmark_run_id=benchmark_run_id
            )
        return benchmark_runs

    @traceable(name="Kraken Client Summary Process", run_type="chain")
    def summary_process(self, benchmark_run_id: str) -> str:
        """Process a summary analysis (runs deterministic SQL templates)."""
        benchmark_runs = self._retrieve_traces_if_needed(benchmark_run_id)
        for benchmark_run in benchmark_runs:
            if (
                self.ocean.analyses.query(
                    benchmark_run_id=benchmark_run_id, task_id=benchmark_run.task_id
                )
                is None
            ):
                self.task_process(benchmark_run_id, benchmark_run.task_id)
        instruction = f"Analyze the benchmark run {benchmark_run_id}. I want to identify how to optimize prompts to improve performance."
        return self._process(instruction, "summary", benchmark_run_id=benchmark_run_id)

    @traceable(name="Kraken Client Task Process", run_type="chain")
    def task_process(self, benchmark_run_id: str, task_id: str) -> str:
        """Process a task-specific analysis."""
        self._retrieve_traces_if_needed(benchmark_run_id)
        instruction = f"""Analyze the task {task_id} for benchmark run {benchmark_run_id}. I want to identify how to optimize prompts to improve performance."""
        return self._process(
            instruction,
            "benchmark-task",
            benchmark_run_id=benchmark_run_id,
            task_id=task_id,
        )
