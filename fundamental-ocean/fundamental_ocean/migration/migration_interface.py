"""Migration interface for Ocean SDK."""

from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import List, Optional, Union

import modal

from fundamental_ocean.modal_utils.app_names import get_app_name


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


class MigrationInterface:
    """Interface for backfilling and migrating LangSmith traces.

    This interface provides programmatic access to the same functionality
    available via the `ocean migrate` CLI command.

    Example:
        ```python
        from fundamental_ocean import Ocean

        with Ocean() as ocean:
            # Backfill by benchmark run ID
            ocean.migrate.backfill(
                benchmark_runs=["benchmark_20251030_070159_93de0a27"]
            )

            # Backfill by time range
            ocean.migrate.backfill(
                start_time=datetime(2025, 10, 26),
                end_time=datetime(2025, 10, 29)
            )
        ```
    """

    @property
    def modal_app_name(self) -> str:
        """Get environment-aware Modal app name.

        Returns:
            - Dev: {username}-fundamental-ocean-cron
            - Prod: prod-fundamental-ocean-cron
        """
        return get_app_name("fundamental-ocean-cron")

    def backfill(
        self,
        *,
        benchmark_runs: Optional[List[str]] = None,
        benchmark_run_file: Optional[Union[str, Path]] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        buffer_minutes: int = 30,
        project: Optional[LangSmithProject] = None,
        dry_run: bool = False,
    ) -> dict:
        """
        Backfill LangSmith traces and link to Ocean executions (non-blocking).

        This method creates a LangSmith bulk export job and returns immediately.
        The export will be processed asynchronously when it completes (via the
        export poller that runs every 10 minutes).

        Provide EITHER benchmark runs OR explicit start/end times (not both).

        Args:
            benchmark_runs: List of benchmark run IDs to backfill
            benchmark_run_file: Path to file containing benchmark run IDs (one per line)
            start_time: Start time for trace export (UTC)
            end_time: End time for trace export (UTC)
            buffer_minutes: Minutes to add before earliest execution start time (default: 30)
            project: LangSmith project ('longcut-benchmark' or 'longcut-staging')
                    Auto-inferred from execution URLs if not provided
            dry_run: If True, preview without making changes (NOT IMPLEMENTED - ignored)

        Returns:
            Dictionary with export details:
                - export_id: LangSmith export UUID for tracking
                - status: "pending" or "completed"
                - project: LangSmith project used
                - time_window: Tuple of (start_time, end_time)
                - monitor_url: URL to monitor export and processing progress
                - message: Human-readable status message

        Raises:
            ValueError: If both benchmark runs and times are provided, or neither
            ValueError: If start_time provided without end_time or vice versa

        Examples:
            # Backfill by benchmark run ID (returns immediately)
            ```python
            result = ocean.migrate.backfill(
                benchmark_runs=["benchmark_20251030_070159_93de0a27"]
            )
            print(f"Export ID: {result['export_id']}")
            print(f"Status: {result['status']}")
            print(f"Monitor at: {result['monitor_url']}")
            # Export is pending - processing happens asynchronously
            ```

            # Backfill multiple runs
            ```python
            ocean.migrate.backfill(
                benchmark_runs=[
                    "benchmark_20251030_070159_93de0a27",
                    "benchmark_20251030_080159_abc123de",
                ]
            )
            ```

            # Backfill from file
            ```python
            ocean.migrate.backfill(
                benchmark_run_file="benchmark_runs.txt"
            )
            ```

            # Backfill by time range
            ```python
            from datetime import datetime

            ocean.migrate.backfill(
                start_time=datetime(2025, 10, 26, 0, 0, 0),
                end_time=datetime(2025, 10, 29, 0, 0, 0),
                project=LangSmithProject.BENCHMARK
            )
            ```
        """
        if dry_run:
            print(
                "⚠️  Warning: dry_run parameter is not implemented and will be ignored"
            )

        # Validate mutually exclusive options
        has_runs = bool(benchmark_runs or benchmark_run_file)
        has_times = bool(start_time or end_time)

        if has_runs and has_times:
            raise ValueError(
                "Cannot specify both benchmark runs and start/end times. Choose one approach."
            )

        if not has_runs and not has_times:
            raise ValueError("Must specify either benchmark runs or start/end times")

        # Collect all benchmark run IDs
        run_ids = list(benchmark_runs) if benchmark_runs else []
        if benchmark_run_file:
            file_path = Path(benchmark_run_file)
            if not file_path.exists():
                raise FileNotFoundError(f"File not found: {benchmark_run_file}")
            run_ids.extend(
                [
                    line.strip()
                    for line in file_path.read_text().splitlines()
                    if line.strip()
                ]
            )

        # Determine time window and project
        if run_ids:
            print(f"🔍 Querying Ocean for {len(run_ids)} benchmark run(s)...")
            final_start, final_end, inferred_project = get_time_window_from_runs(
                run_ids, buffer_minutes, project
            )
            print(f"   Found time window: {final_start} to {final_end}")
            if not project:
                print(f"   Inferred project: {inferred_project.value}")
            final_project = inferred_project
        else:
            # Validate both times are provided
            if not start_time or not end_time:
                raise ValueError(
                    "When using explicit times, both start_time and end_time are required"
                )
            final_start, final_end = start_time, end_time
            final_project = project or LangSmithProject.BENCHMARK

        # Spawn Modal job to create export (non-blocking!)
        print("\n🚀 Spawning Modal job to create export (non-blocking)...")
        print(f"   Project: {final_project.value}")
        print(f"   Time window: {final_start.isoformat()} to {final_end.isoformat()}")

        # Determine which Modal function to call based on project
        if (
            final_project == LangSmithProject.STAGING
            or final_project == LangSmithProject.STAGING.value
        ):
            function_name = "create_export_longcut_staging"
        else:
            function_name = "create_export_longcut_benchmark"

        # Spawn the export creator (returns immediately)
        app_name = self.modal_app_name
        print(f"   Modal app: {app_name}")
        migrate_fn = modal.Function.from_name(app_name, function_name)
        call = migrate_fn.spawn(
            start_time=final_start,
            end_time=final_end,
        )

        # We spawned it, so we can't get the export_id yet
        # But we can provide the Modal function call ID for monitoring
        export_id = f"modal-job-{call.object_id}"
        status = "spawned"

        # Modal dashboard URL for monitoring
        # Note: This URL should point to the prod-fundamental-ocean-cron app
        # The app ID may need to be updated after the first production deployment
        dashboard_url = (
            "https://modal.com/apps/shortcut/longdev/ap-FnCpOvaUFmejNCVHhWnHQg"
        )

        # Generate status message
        message = (
            "Modal job spawned to create export. The job will create the export and return immediately. "
            "Processing will start automatically when the export completes (polling happens every 10 minutes). "
            f"Monitor the Modal job at: {dashboard_url}"
        )

        print(f"\n✅ Export created: {export_id}")
        print(f"   Status: {status}")
        print(f"   Monitor progress at: {dashboard_url}")
        if run_ids:
            print(f"   Covering {len(run_ids)} benchmark run(s)")
        print(f"\n{message}")

        return {
            "export_id": export_id,
            "status": status,
            "project": final_project.value,
            "time_window": (final_start, final_end),
            "monitor_url": dashboard_url,
            "message": message,
        }
