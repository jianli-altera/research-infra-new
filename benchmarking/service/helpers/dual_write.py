"""Helper functions for dual-writing benchmark runs to both legacy and Ocean tables.

This module provides utilities to write benchmark run data to both:
- benchmark_runs (legacy table with completion tracking)
- ocean_benchmark_runs (new Ocean data lake table)

This dual-write approach supports gradual migration from legacy infrastructure
to the Ocean SDK while maintaining backwards compatibility.
"""

import logging
from typing import Dict, Optional

from fundamental_ocean import Ocean
from fundamental_ocean.models import BenchmarkRun, TaskRun, VerificationType

logger = logging.getLogger(__name__)


async def write_to_ocean_benchmark_runs(
    run_id: str,
    benchmark_type: str,
    task_runs: Dict[str, int],  # task_id -> repeat_count (legacy format)
    agent_server_url: Optional[str] = None,
    api_url: Optional[str] = None,
    agent_commit_id: Optional[str] = None,
    description: Optional[str] = None,
    metadata: Optional[Dict] = None,
    num_verification_runs: int = 1,
    task_uuid_map: Optional[
        Dict[str, str]
    ] = None,  # task_id -> task_uuid (for historical lookups)
) -> bool:
    """
    Write benchmark run to ocean_benchmark_runs table.

    Converts legacy format (task_id -> repeat_count) to Ocean format (TaskRun objects).
    This function is designed to be called after db.create_benchmark_run() to maintain
    dual-write behavior during migration.

    Args:
        run_id: Unique benchmark run identifier
        benchmark_type: Type of benchmark ('shortcut' or 'longcut')
        task_runs: Dict mapping task_id to repeat_count (legacy format)
        agent_server_url: URL of the agent server (maps to legacy target_url)
        api_url: API URL for the benchmark
        agent_commit_id: Git commit ID of the agent
        description: Human-readable description of the run
        metadata: Additional metadata as dict
        num_verification_runs: Number of verification runs per task (for accuracy verification)
        task_uuid_map: Dict mapping task_id to task_uuid (captures which task version was used)

    Returns:
        True if successfully written to Ocean, False otherwise.
        Failures are logged but do not raise exceptions (fire-and-forget pattern).

    Example:
        >>> await write_to_ocean_benchmark_runs(
        ...     run_id="benchmark_20250124_abc123",
        ...     benchmark_type="shortcut",
        ...     task_runs={"task_1": 3, "task_2": 5},
        ...     agent_server_url="https://agent.example.com",
        ...     num_verification_runs=2
        ... )
        True
    """
    try:
        # Convert legacy format (task_id -> repeat_count) to Ocean format (TaskRun objects)
        task_runs_dict = {}
        task_uuid_map = task_uuid_map or {}
        for task_id, repeat_count in task_runs.items():
            task_runs_dict[task_id] = TaskRun(
                task_id=task_id,
                task_uuid=task_uuid_map.get(
                    task_id
                ),  # Capture task version at benchmark time
                task_repeat_count=repeat_count,
                verifier_repeat_counts_per_task_repeat={
                    VerificationType.ACCURACY: num_verification_runs
                },
            )

        # Write to ocean_benchmark_runs using Ocean SDK
        with Ocean() as ocean:
            benchmark_run = BenchmarkRun(
                benchmark_run_id=run_id,
                task_runs=task_runs_dict,
                agent_server_url=agent_server_url,
                api_url=api_url,
                description=description,
                agent_commit_id=agent_commit_id,
                metadata=metadata,
                status_by_execution_id={},
            )
            created = ocean.benchmark_runs.create(benchmark_run)

            if created:
                logger.info(
                    f"Successfully wrote benchmark run {run_id} to ocean_benchmark_runs "
                    f"({len(task_runs)} tasks, type={benchmark_type})"
                )
                return True
            else:
                logger.warning(
                    f"Failed to write benchmark run {run_id} to ocean_benchmark_runs: "
                    f"create() returned None (possible duplicate run_id)"
                )
                return False

    except Exception as e:
        # Log error but don't fail the request - dual-write is best-effort
        # The legacy benchmark_runs table write should have already succeeded
        logger.error(
            f"Error writing benchmark run {run_id} to ocean_benchmark_runs: {e}",
            exc_info=True,
        )
        return False
