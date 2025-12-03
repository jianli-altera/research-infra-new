"""Migration helpers for LangSmith project inference."""

from datetime import datetime, timedelta
from enum import Enum
from typing import List, Optional


class LangSmithProject(str, Enum):
    """LangSmith project options."""

    BENCHMARK = "longcut-benchmark"
    STAGING = "longcut-staging"


# Project inference patterns (same as benchmarking/service/utils.py)
STAGING_PROJECT_PATTERN = "staging.tryshortcut.ai"
STAGING_PROJECT = LangSmithProject.STAGING
PROD_PROJECT_PATTERN = "longcut"
PROD_PROJECT = LangSmithProject.BENCHMARK


def infer_project_from_api_url(api_url: str) -> LangSmithProject:
    """Infer project from api_url."""
    project = STAGING_PROJECT
    if PROD_PROJECT_PATTERN in api_url:
        project = PROD_PROJECT
    return project


def get_time_window_from_runs(
    run_ids: List[str], buffer_minutes: int, project: Optional[LangSmithProject] = None
) -> tuple[datetime, datetime, LangSmithProject]:
    """
    Query Ocean for execution times and compute time window with buffer.

    Returns:
        Tuple of (start_time, end_time, inferred_project)
    """
    # Import here to avoid circular dependency
    from fundamental_ocean.core.ocean import Ocean

    with Ocean() as ocean:
        all_start_times = []
        all_end_times = []
        inferred_project = project or PROD_PROJECT  # Default to prod

        for run_id in run_ids:
            executions = ocean.executions.query(
                benchmark_run_id=run_id,
                limit=1000,
                include_fields=[
                    "benchmark_run_id",
                    "execution_context",
                    "started_at",
                    "ended_at",
                ],
            )

            if not executions:
                print(
                    f"⚠️  Warning: No executions found for benchmark run: {run_id}",
                )
                continue

            print(f"   Found {len(executions)} executions for {run_id}")

            for execution in executions:
                # Infer project from api_url if not explicitly provided
                if not project and execution.execution_context:
                    api_url = execution.execution_context.get("url")
                    if api_url:
                        inferred_project = infer_project_from_api_url(api_url)

                if execution.started_at:
                    # Convert string to datetime if needed
                    started_at = execution.started_at
                    if isinstance(started_at, str):
                        started_at = datetime.fromisoformat(
                            started_at.replace("Z", "+00:00")
                        )
                    all_start_times.append(started_at)

                if execution.ended_at:
                    # Convert string to datetime if needed
                    ended_at = execution.ended_at
                    if isinstance(ended_at, str):
                        ended_at = datetime.fromisoformat(
                            ended_at.replace("Z", "+00:00")
                        )
                    all_end_times.append(ended_at)

        if not all_start_times:
            raise ValueError("No execution times found for provided benchmark runs")

        # Calculate window with buffer
        earliest = min(all_start_times) - timedelta(minutes=buffer_minutes)
        latest = max(all_end_times or all_start_times) + timedelta(hours=2)

        return earliest, latest, inferred_project
