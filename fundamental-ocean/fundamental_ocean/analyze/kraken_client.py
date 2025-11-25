#!/usr/bin/env python3
"""
Kraken Agent Client - Local client interface for calling Modal-deployed Kraken Agent.

This module provides a local client interface that connects to the Modal-deployed
Kraken Agent system, allowing local code to trigger analysis and report generation
on Modal's cloud infrastructure.
"""

from __future__ import annotations

import logging
from typing import Optional, List, Dict, Any
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from langsmith import traceable

from fundamental_ocean.analyze.models import (
    KrakenAnalysisRequest,
    KrakenAnalysisResponse,
)
from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.modal_utils.app_names import get_modal_url
from fundamental_ocean.modal_utils.constants import OCEAN_KRAKEN
from fundamental_ocean.analyze.constants import (
    TRACE_COMBINATION_PROMPT,
    TASK_COMBINATION_PROMPT,
    KRAKEN_ERROR_PREFIX,
)
from fundamental_ocean.models import ExecutionStatus


logger = logging.getLogger(__name__)

# Debug flag: Set to True to force regeneration of all analyses instead of fetching existing ones
# When False (default), the client will fetch existing analyses from the database
# When True, it will always regenerate analyses even if they already exist
REGENERATE_ANALYSES = False


class KrakenAgentClient:
    """
    Local client interface for calling the Modal-deployed Kraken Agent system.

    This client provides a simple interface for local code to trigger analysis
    and report generation on Modal's cloud infrastructure without needing to
    manage the complex agent orchestration locally.
    """

    def __init__(
        self,
        model_name: str = "claude-sonnet-4-5-20250929",
        endpoint_url: Optional[str] = None,
        console: Optional[Any] = None,
    ) -> None:
        """Initialize the Kraken Agent Client."""
        self.model_name = model_name
        self.endpoint_url = endpoint_url or get_modal_url(OCEAN_KRAKEN, "run-analysis")
        self._ocean = None
        self.console = console

    @property
    def ocean(self) -> Ocean:
        """Get or create Ocean instance (lazy loading)."""
        if self._ocean is None:
            self._ocean = Ocean()
        return self._ocean

    def close(self) -> None:
        """Close Ocean connection."""
        if self._ocean is not None:
            self._ocean.close()
            self._ocean = None

    def __enter__(self) -> "KrakenAgentClient":
        """Context manager entry."""
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Context manager exit."""
        self.close()

    def __del__(self):
        """Destructor to ensure cleanup."""
        self.close()

    def _get_trace_ids(
        self, benchmark_run_id: str, task_id: Optional[str] = None
    ) -> List[str]:
        """Get trace IDs for a benchmark run, optionally filtered by task_id.

        Args:
            benchmark_run_id: The benchmark run ID to query
            task_id: Optional task ID to filter by

        Returns:
            List of trace ID strings
        """
        try:
            executions = self.ocean.executions.query(
                benchmark_run_id=benchmark_run_id, task_id=task_id
            )

            if not executions:
                logger.warning(
                    f"No executions found for benchmark_run_id={benchmark_run_id}, task_id={task_id}"
                )
                return []

            trace_ids = [e.id for e in executions]
            logger.info(
                f"Found {len(trace_ids)} trace IDs for benchmark {benchmark_run_id}"
            )
            return trace_ids

        except Exception as e:
            logger.error(f"Error getting trace IDs: {e}")
            return []

    def _log(self, message: str, level: str = "info") -> None:
        """Helper to log messages to console or stdout."""
        color_map = {
            "info": "blue",
            "success": "green",
            "warning": "yellow",
            "error": "red",
        }
        color = color_map.get(level, "white")

        if self.console:
            self.console.print(f"[{color}]{message}[/{color}]")
        else:
            print(message)

    def _update_execution_status(
        self,
        benchmark_run_id: str,
        execution_id: str,
        status: ExecutionStatus,
        status_reason: Optional[str] = None,
    ) -> None:
        """Update execution status in Ocean using unified status manager.

        Args:
            benchmark_run_id: The benchmark run ID
            execution_id: The execution ID (trace ID)
            status: The execution status to set
            status_reason: Optional reason for the status (especially for failures)
        """
        try:
            self.ocean.status.update_execution_status(
                execution_id=execution_id,
                status=status,
                status_reason=status_reason,
                benchmark_run_id=benchmark_run_id,
            )
            logger.info(f"Updated execution {execution_id} status to {status.value}")
        except Exception as e:
            logger.error(f"Failed to update execution status for {execution_id}: {e}")

    def _process_trace(
        self, benchmark_run_id: str, task_id: str, trace_ids: List[str]
    ) -> List[Dict[str, Any]]:
        """Process trace analysis - analyzes multiple traces in parallel and saves each.

        Args:
            benchmark_run_id: Benchmark run ID for saving analyses
            task_id: Task ID for saving analyses
            trace_ids: List of trace IDs to analyze in parallel

        Returns:
            List of dicts with trace_id, status, analysis text, and error information
            Status can be: "success", "failed", "error", "skipped"
        """
        self._log(f"Analyzing {len(trace_ids)} traces in parallel...", "warning")

        results = []
        completed_count = 0

        def _process_single_trace(tid: str) -> Dict[str, Any]:
            """Process a single trace and return structured result."""
            try:
                # Check if analysis exists (when not regenerating)
                if not REGENERATE_ANALYSES:
                    existing = self.ocean.analyses.get(
                        benchmark_run_id=benchmark_run_id,
                        task_id=task_id,
                        trace_ids=[tid],
                    )
                    if existing:
                        # Analysis already exists, update status
                        if benchmark_run_id:
                            self._update_execution_status(
                                benchmark_run_id=benchmark_run_id,
                                execution_id=tid,
                                status=ExecutionStatus.COMPLETED,
                            )
                        return {
                            "trace_id": tid,
                            "status": "skipped",
                            "reason": "exists",
                            "analysis": existing.analysis,
                        }

                # Update execution status to ANALYSING
                if benchmark_run_id:
                    self._update_execution_status(
                        benchmark_run_id=benchmark_run_id,
                        execution_id=tid,
                        status=ExecutionStatus.ANALYSING,
                    )

                # Run analysis
                analysis = self._analyze_single_trace(tid)

                # Check for errors
                if analysis.startswith(KRAKEN_ERROR_PREFIX):
                    # Update execution status to ANALYSIS_FAILED
                    # (the analysis error is stored, and execution status reflects the failure)
                    if benchmark_run_id:
                        self._update_execution_status(
                            benchmark_run_id=benchmark_run_id,
                            execution_id=tid,
                            status=ExecutionStatus.ANALYSIS_FAILED,
                            status_reason=f"Kraken analysis failed: {analysis[:200]}",
                        )
                    return {
                        "trace_id": tid,
                        "status": "failed",
                        "error": analysis,
                        "analysis": analysis,
                    }

                # Save to database
                if not benchmark_run_id:
                    return {
                        "trace_id": tid,
                        "status": "success",
                        "analysis": analysis,
                        "warning": "not saved - no benchmark_run_id",
                    }

                try:
                    self.ocean.analyses.upsert(
                        analysis,
                        benchmark_run_id=benchmark_run_id,
                        task_id=task_id,
                        trace_ids=[tid],
                    )

                    # Update execution status to COMPLETED after successful analysis
                    self._update_execution_status(
                        benchmark_run_id=benchmark_run_id,
                        execution_id=tid,
                        status=ExecutionStatus.COMPLETED,
                    )

                    return {"trace_id": tid, "status": "success", "analysis": analysis}
                except Exception as save_error:
                    logger.error(
                        f"Failed to save trace analysis for {tid}: {save_error}"
                    )

                    # Update to ANALYSIS_FAILED if save fails (even though analysis succeeded)
                    self._update_execution_status(
                        benchmark_run_id=benchmark_run_id,
                        execution_id=tid,
                        status=ExecutionStatus.ANALYSIS_FAILED,
                        status_reason=f"Failed to save analysis: {str(save_error)[:200]}",
                    )

                    return {
                        "trace_id": tid,
                        "status": "success",
                        "analysis": analysis,
                        "warning": f"analysis completed but save failed: {str(save_error)}",
                    }

            except Exception as e:
                logger.exception(f"Error processing trace {tid}: {e}")
                # Update execution status to ANALYSIS_FAILED on exception
                # (the error is captured, and execution status reflects the failure)
                if benchmark_run_id:
                    self._update_execution_status(
                        benchmark_run_id=benchmark_run_id,
                        execution_id=tid,
                        status=ExecutionStatus.ANALYSIS_FAILED,
                        status_reason=f"Exception during analysis: {str(e)[:200]}",
                    )
                return {
                    "trace_id": tid,
                    "status": "error",
                    "error": str(e),
                    "analysis": f"{KRAKEN_ERROR_PREFIX} {str(e)}",
                }

        with ThreadPoolExecutor(max_workers=min(len(trace_ids), 10)) as executor:
            future_to_trace = {
                executor.submit(_process_single_trace, tid): tid for tid in trace_ids
            }

            for future in as_completed(future_to_trace):
                tid = future_to_trace[future]
                completed_count += 1

                result = future.result()
                results.append(result)

                # Log based on status
                status = result["status"]
                if status == "success":
                    self._log(
                        f"✓ [{completed_count}/{len(trace_ids)}] Completed: {tid}",
                        "success",
                    )
                    if "warning" in result:
                        self._log(f"  ⚠ Warning: {result['warning']}", "warning")
                elif status == "skipped":
                    self._log(
                        f"○ [{completed_count}/{len(trace_ids)}] Skipped: {tid} ({result.get('reason', 'unknown')})",
                        "info",
                    )
                elif status == "failed":
                    self._log(
                        f"✗ [{completed_count}/{len(trace_ids)}] Failed: {tid}", "error"
                    )
                    self._log(
                        f"  Error: {result.get('error', 'Unknown error')}", "error"
                    )
                elif status == "error":
                    self._log(
                        f"✗ [{completed_count}/{len(trace_ids)}] Error: {tid}", "error"
                    )
                    self._log(f"  {result.get('error', 'Unknown error')}", "error")

        # Aggregate and report results
        success_count = sum(1 for r in results if r["status"] == "success")
        failed_count = sum(1 for r in results if r["status"] == "failed")
        error_count = sum(1 for r in results if r["status"] == "error")
        skipped_count = sum(1 for r in results if r["status"] == "skipped")

        self._log(f"\nTrace Analysis Summary:", "info")
        self._log(f"  ✓ Success: {success_count}", "success")
        if skipped_count > 0:
            self._log(f"  ○ Skipped: {skipped_count}", "info")
        if failed_count > 0:
            self._log(f"  ✗ Failed: {failed_count}", "error")
        if error_count > 0:
            self._log(f"  ✗ Errors: {error_count}", "error")

        # Show detailed errors if any
        if failed_count > 0 or error_count > 0:
            self._log(f"\nDetailed Errors:", "error")
            for r in results:
                if r["status"] in ["failed", "error"]:
                    error_msg = r.get("error", "Unknown error")
                    self._log(f"  - {r['trace_id']}: {error_msg}", "error")

        return results

    def _combine_trace_analyses(
        self, trace_analyses: List[Dict[str, str]], benchmark_run_id: str
    ) -> str:
        """Combine multiple trace analyses into a task-level analysis."""
        try:
            analyses_text = ""
            for i, analysis in enumerate(trace_analyses, 1):
                trace_id = analysis.get("trace_id", f"Trace {i}")
                analyses_text += (
                    f"\n--- Trace Analysis {i} (Trace ID: {trace_id[:12]}...) ---\n"
                )
                analyses_text += analysis["analysis"]
                analyses_text += "\n"

            prompt = TRACE_COMBINATION_PROMPT.format(
                benchmark_run_id=benchmark_run_id, analyses_text=analyses_text
            )

            return self._call_llm_for_analysis(prompt)

        except Exception as e:
            error_msg = f"{KRAKEN_ERROR_PREFIX} Error combining trace analyses for task: {str(e)}"
            logger.error(error_msg)
            return error_msg

    def _call_llm_for_analysis(self, prompt: str, use_caching: bool = True) -> str:
        """Call Anthropic LLM to analyze and combine content.

        Args:
            prompt: The prompt to send to the LLM
            use_caching: Whether to enable prompt caching (default: True)
        """
        import anthropic
        import os

        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            return (
                f"{KRAKEN_ERROR_PREFIX} ANTHROPIC_API_KEY environment variable not set"
            )

        client = anthropic.Anthropic(api_key=api_key)

        # Structure the message with cache control if enabled
        if use_caching:
            # Enable prompt caching by marking the prompt content
            message_content = [
                {"type": "text", "text": prompt, "cache_control": {"type": "ephemeral"}}
            ]
        else:
            message_content = prompt

        response = client.messages.create(
            model=self.model_name,
            max_tokens=4000,
            temperature=0.1,
            messages=[{"role": "user", "content": message_content}],
        )
        return response.content[0].text

    def _combine_task_analyses(
        self, task_analyses: List[Dict[str, str]], benchmark_run_id: str
    ) -> str:
        """Combine multiple task analyses into a summary analysis."""
        try:
            analyses_text = ""
            for i, analysis in enumerate(task_analyses, 1):
                task_id = analysis.get("task_id", f"Task {i}")
                analyses_text += f"\n--- Task Analysis {i} (Task ID: {task_id}) ---\n"
                analyses_text += analysis["analysis"]
                analyses_text += "\n"

            prompt = TASK_COMBINATION_PROMPT.format(
                benchmark_run_id=benchmark_run_id, analyses_text=analyses_text
            )

            return self._call_llm_for_analysis(prompt)

        except Exception as e:
            error_msg = f"{KRAKEN_ERROR_PREFIX} Error combining task analyses into summary: {str(e)}"
            logger.error(error_msg)
            return error_msg

    def _process_task(self, benchmark_run_id: str, task_id: str) -> str:
        """Process task analysis: analyze traces → combine → save.

        Args:
            benchmark_run_id: Benchmark run ID
            task_id: Task ID

        Returns:
            Task analysis text
        """
        # If not regenerating, try to fetch existing analyses
        if not REGENERATE_ANALYSES:
            self._log(f"Fetching existing analyses for task {task_id}...", "info")

            # Try to get existing task analysis (task_id set, trace_ids should be NULL)
            existing_task_analysis = self.ocean.analyses.get(
                benchmark_run_id=benchmark_run_id, task_id=task_id
            )

            if existing_task_analysis:
                self._log(f"✓ Found existing task analysis for {task_id}", "success")
                return existing_task_analysis.analysis
            else:
                self._log(
                    f"No existing task analysis found for {task_id}, generating new one...",
                    "warning",
                )

        # Generate new analyses (original behavior)
        trace_ids = self._get_trace_ids(benchmark_run_id, task_id)

        if not trace_ids:
            return f"No traces found for task {task_id} in benchmark run {benchmark_run_id}"

        self._log(f"\nFound {len(trace_ids)} traces in task {task_id}", "info")

        # Step 1: Analyze traces and save each individually using _process_trace
        trace_analyses = self._process_trace(
            benchmark_run_id=benchmark_run_id, task_id=task_id, trace_ids=trace_ids
        )

        if not trace_analyses:
            return f"No trace analyses could be generated for task {task_id}"

        # Step 2: Combine trace analyses into task analysis
        self._log(
            f"Combining {len(trace_analyses)} trace analyses into task analysis...",
            "warning",
        )
        task_analysis = self._combine_trace_analyses(trace_analyses, benchmark_run_id)

        # Step 3: Save task analysis
        try:
            self.ocean.analyses.upsert(
                task_analysis, benchmark_run_id=benchmark_run_id, task_id=task_id
            )
            self._log("✓ Task analysis completed and saved", "success")
            logger.info(f"Task analysis completed for {task_id}")
        except Exception as e:
            logger.error(f"✗ Failed to save task analysis for {task_id}: {e}")
            self._log(f"Failed to save task analysis: {e}", "error")
            # Return analysis even if save fails
            return task_analysis

        return task_analysis

    def _process_summary(self, benchmark_run_id: str) -> str:
        """Process summary analysis: get tasks → generate task analyses → combine → save.

        Args:
            benchmark_run_id: Benchmark run ID

        Returns:
            Summary analysis text
        """
        # When not regenerating, check if summary exists
        # But still ensure task and trace analyses are generated for completeness
        summary_exists = False
        existing_summary_text = None

        if not REGENERATE_ANALYSES:
            self._log(
                f"Checking for existing summary analysis for benchmark {benchmark_run_id}...",
                "info",
            )

            # Try to get existing summary analysis (task_id and trace_ids should be NULL)
            existing_summary = self.ocean.analyses.get(
                benchmark_run_id=benchmark_run_id, task_id=None
            )

            if existing_summary:
                self._log(f"✓ Found existing summary analysis", "success")
                summary_exists = True
                existing_summary_text = existing_summary.analysis
            else:
                self._log(
                    f"No existing summary analysis found, will generate new one...",
                    "warning",
                )

        # Generate new analyses (original behavior)
        all_executions = self.ocean.executions.query(benchmark_run_id=benchmark_run_id)

        if not all_executions:
            return f"No executions found for benchmark run {benchmark_run_id}"

        # Get unique task IDs
        task_ids = list(set([e.task_id for e in all_executions if e.task_id]))

        if not task_ids:
            return f"No tasks found in benchmark run {benchmark_run_id}"

        self._log(f"\nFound {len(task_ids)} tasks in benchmark run", "info")

        # Step 1: Generate task analyses for all tasks (pass regenerate through)
        self._log(f"Generating task analyses for {len(task_ids)} tasks...", "warning")
        task_analyses = []
        for task_id in task_ids:
            try:
                self._log(f"Generating task analysis for: {task_id}", "info")
                # Generate task analysis (which will analyze traces)
                task_analysis_result = self._process_task(benchmark_run_id, task_id)

                task_analyses.append(
                    {"task_id": task_id, "analysis": task_analysis_result}
                )
            except Exception as e:
                self._log(
                    f"✗ Failed to generate task analysis for {task_id}: {str(e)}",
                    "error",
                )
                logger.error(f"Failed to generate task analysis for {task_id}: {e}")

        if not task_analyses:
            return f"No task analyses could be generated for benchmark run {benchmark_run_id}"

        # If summary already exists, return it (task and trace analyses now ensured)
        if summary_exists:
            self._log(
                "✓ All task and trace analyses ensured, returning existing summary",
                "success",
            )
            return existing_summary_text

        # Step 2: Combine task analyses into summary (only if summary doesn't exist)
        self._log(
            f"Combining {len(task_analyses)} task analyses into summary...", "warning"
        )
        summary_analysis = self._combine_task_analyses(task_analyses, benchmark_run_id)

        # Step 3: Save summary analysis
        try:
            self.ocean.analyses.upsert(
                summary_analysis, benchmark_run_id=benchmark_run_id, task_id=None
            )
            self._log("✓ Summary analysis completed and saved", "success")
            logger.info(f"Summary analysis completed for {benchmark_run_id}")
        except Exception as e:
            logger.error(
                f"✗ Failed to save summary analysis for {benchmark_run_id}: {e}"
            )
            self._log(f"Failed to save summary analysis: {e}", "error")
            # Return analysis even if save fails
            return summary_analysis

        return summary_analysis

    def _process(
        self,
        command: str,
        benchmark_run_id: Optional[str] = None,
        task_id: Optional[str] = None,
        trace_id: Optional[str] = None,
    ) -> str:
        """
        Process a research instruction through the Modal-deployed Kraken agent.

        Args:
            command: The command type (summary, benchmark-task, trace)
            benchmark_run_id: The benchmark run ID for organizing files
            task_id: Optional task ID for task-specific analysis
            trace_id: Optional trace ID for single trace analysis

        Returns:
            The final research output or report
        """
        try:
            if command == "trace":
                # Single trace command - wrap in list and return first result's analysis
                if not trace_id:
                    return (
                        f"{KRAKEN_ERROR_PREFIX} trace_id is required for trace command"
                    )
                results = self._process_trace(benchmark_run_id, task_id, [trace_id])
                return (
                    results[0]["analysis"]
                    if results
                    else f"{KRAKEN_ERROR_PREFIX} No analysis generated"
                )
            elif command == "benchmark-task":
                return self._process_task(benchmark_run_id, task_id)
            elif command == "summary":
                return self._process_summary(benchmark_run_id)

        except Exception as e:
            logger.error(f"Error in _process: {e}")
            return f"{KRAKEN_ERROR_PREFIX} {str(e)}"

    def _analyze_single_trace(self, trace_id: str) -> str:
        """Analyze a single trace using the Modal endpoint."""
        try:
            # Create the request payload
            request_data = KrakenAnalysisRequest(
                command="trace",
                trace_id=trace_id,
                model_name=self.model_name,
            )

            # Make HTTP POST request to the Modal endpoint
            response = requests.post(
                self.endpoint_url,
                json=request_data.model_dump(),
                headers={"Content-Type": "application/json"},
                timeout=1800,
            )

            response.raise_for_status()
            response_data = response.json()
            kraken_response = KrakenAnalysisResponse(**response_data)

            if not kraken_response.success:
                # Error already has KRAKEN_ERROR_PREFIX from modal_app
                error_msg = kraken_response.error
                logger.error(error_msg)
                return error_msg

            return kraken_response.result

        except Exception as e:
            logger.error(f"Error analyzing single trace: {e}")
            return f"{KRAKEN_ERROR_PREFIX} {str(e)}"

    def summary_process(self, benchmark_run_id: str) -> str:
        """Process a summary analysis for all traces in a benchmark run.

        Args:
            benchmark_run_id: The benchmark run ID

        Returns:
            Summary analysis text

        Note:
            Behavior is controlled by the REGENERATE_ANALYSES module variable.
            Set REGENERATE_ANALYSES = True to force regeneration.
        """
        return self._process_summary(benchmark_run_id)

    def task_process(self, benchmark_run_id: str, task_id: str) -> str:
        """Process a task-specific analysis for all traces in a specific task.

        Args:
            benchmark_run_id: The benchmark run ID
            task_id: The task ID

        Returns:
            Task analysis text

        Note:
            Behavior is controlled by the REGENERATE_ANALYSES module variable.
            Set REGENERATE_ANALYSES = True to force regeneration.
        """
        return self._process_task(benchmark_run_id, task_id)

    def trace_process(self, trace_id: str) -> str:
        """Process a single trace analysis.

        Args:
            trace_id: The trace ID to analyze

        Returns:
            Trace analysis text
        """
        # Get execution to retrieve benchmark_run_id and task_id
        execution = self.ocean.executions.get(trace_id=trace_id)
        if not execution:
            return f"{KRAKEN_ERROR_PREFIX} Trace {trace_id} not found in database"

        benchmark_run_id = execution.benchmark_run_id
        task_id = execution.task_id

        return self._process(
            command="trace",
            benchmark_run_id=benchmark_run_id,
            task_id=task_id,
            trace_id=trace_id,
        )
