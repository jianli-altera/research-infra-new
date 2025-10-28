"""CSV export utilities for benchmark run endpoints."""

import csv
import io
import logging
from typing import Any, Dict, List

from fastapi.responses import JSONResponse, StreamingResponse

logger = logging.getLogger(__name__)


def generate_benchmark_run_csv(run, benchmark_run_id: str, execution_summary: dict):
    """Generate CSV response for benchmark run details.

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
                "status",
                "execution_id",
                "trial_number",
                "created_at",
                "updated_at",
                "agent_commit_id",
            ]
        )

        # Write task rows
        if run.task_runs:
            for task_id, task_data in run.task_runs.items():
                if isinstance(task_data, dict):
                    writer.writerow(
                        [
                            benchmark_run_id,
                            task_id,
                            task_data.get("status", ""),
                            task_data.get("execution_id", ""),
                            task_data.get("trial_number", ""),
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
    include_trace: bool = False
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
