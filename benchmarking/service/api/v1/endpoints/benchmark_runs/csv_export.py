"""CSV export utilities for benchmark run endpoints."""

import csv
import io
import logging
from typing import Any, Dict, List

from fastapi.responses import JSONResponse, StreamingResponse

logger = logging.getLogger(__name__)


def generate_benchmark_run_csv(run, benchmark_run_id: str, execution_summary: dict):
    """Generate CSV response for benchmark run details.

    The CSV contains two types of rows:
    1. Task-level rows: One row per task with task_repeat_count
    2. Execution-level rows: One row per execution_id with status

    This provides a complete view of both task configuration and execution status.

    Args:
        run: Benchmark run object
        benchmark_run_id: ID of the benchmark run
        execution_summary: Summary of execution statuses

    Returns:
        StreamingResponse with CSV data or JSONResponse on error
    """
    try:
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output)

        # Write header
        writer.writerow(
            [
                "benchmark_run_id",
                "task_id",
                "task_repeat_count",
                "execution_id",
                "status",
                "created_at",
                "updated_at",
                "agent_commit_id",
            ]
        )

        # Write execution-level rows from status_by_execution_id
        # This shows each individual execution and its status
        if run.status_by_execution_id:
            for execution_id, status in run.status_by_execution_id.items():
                # Extract task_id from execution_id if possible
                # Execution IDs often contain task_id as part of the identifier
                task_id = ""
                if run.task_runs:
                    # Try to match execution_id to a task_id
                    for tid in run.task_runs.keys():
                        if tid in execution_id:
                            task_id = tid
                            break

                writer.writerow(
                    [
                        benchmark_run_id,
                        task_id,
                        "",  # task_repeat_count not applicable for execution rows
                        execution_id,
                        status
                        if isinstance(status, str)
                        else (status.value if status else ""),
                        run.created_at or "",
                        run.updated_at or "",
                        run.agent_commit_id or "",
                    ]
                )

        # If no execution data, write task-level rows
        # This shows the task configuration
        elif run.task_runs:
            for task_id, task_data in run.task_runs.items():
                # task_data is a TaskRun object or dict with: task_id, task_repeat_count, verifier_repeat_counts
                if isinstance(task_data, dict):
                    repeat_count = task_data.get("task_repeat_count", "")
                else:
                    # TaskRun Pydantic model
                    repeat_count = getattr(task_data, "task_repeat_count", "")

                writer.writerow(
                    [
                        benchmark_run_id,
                        task_id,
                        repeat_count,
                        "",  # No execution_id for task-level rows
                        "",  # No status for task-level rows
                        run.created_at or "",
                        run.updated_at or "",
                        run.agent_commit_id or "",
                    ]
                )

        # Prepare streaming response
        output.seek(0)
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=benchmark_run_{benchmark_run_id}.csv"
            },
        )

    except Exception as e:
        logger.error(f"Error generating CSV: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to generate CSV", "detail": str(e)},
        )


def generate_task_execution_csv(
    benchmark_run_id: str,
    task_id: str,
    executions: List[Dict[str, Any]],
    include_trace: bool = False,
):
    """Generate CSV response for task execution details.

    Args:
        benchmark_run_id: ID of the benchmark run
        task_id: ID of the task
        executions: List of execution dictionaries
        include_trace: Whether to include agent trace in output

    Returns:
        StreamingResponse with CSV data or JSONResponse on error
    """
    try:
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output)

        # Write header
        header = [
            "benchmark_run_id",
            "task_id",
            "execution_id",
            "status",
            "started_at",
            "ended_at",
            "duration_ms",
            "avg_verification_score",
        ]
        if include_trace:
            header.append("agent_trace")
        writer.writerow(header)

        # Write execution rows
        for execution in executions:
            row = [
                benchmark_run_id,
                task_id,
                execution.get("id", ""),
                execution.get("status", ""),
                execution.get("started_at", ""),
                execution.get("ended_at", ""),
                execution.get("duration_ms", ""),
                execution.get("avg_verification_score", ""),
            ]
            if include_trace:
                row.append(execution.get("agent_trace", ""))
            writer.writerow(row)

        # Prepare streaming response
        output.seek(0)
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=task_{task_id}_executions.csv"
            },
        )

    except Exception as e:
        logger.error(f"Error generating task CSV: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to generate CSV", "detail": str(e)},
        )
