"""Factory methods and helper functions for creating SpreadsheetEnv instances."""

import logging
from typing import Optional, Tuple

from sheet_env_sdk.config import Config
from sheet_env_sdk.models import TaskDefinition
from sheet_env_sdk.clients import BenchmarkClient

logger = logging.getLogger(__name__)


async def from_task(
    task_id: str,
    *,
    config: Optional[Config] = None,
    session_id: Optional[str] = None,
    spreadsheet_type: str = "spreadjs",
    use_proxy: bool = True,
    # Legacy parameters
    session_base_url: Optional[str] = None,
    agent_base_url: Optional[str] = None,
    benchmark_base_url: Optional[str] = None,
    verification_base_url: Optional[str] = None,
    bearer_token: Optional[str] = None,
    timeout_seconds: Optional[int] = None,
) -> Tuple["SpreadsheetEnv", TaskDefinition]:
    """Create a SpreadsheetEnv from a task ID.

    This fetches the task definition from the benchmark service and
    creates an environment with the initial file pre-configured.

    Args:
        task_id: Task ID to fetch from benchmark service
        config: Optional Config object
        session_id: Optional session identifier
        spreadsheet_type: Type of spreadsheet
        use_proxy: Whether to use proxy
        (plus legacy parameters for backward compatibility)

    Returns:
        Tuple of (SpreadsheetEnv, TaskDefinition)
    """
    from .core import SpreadsheetEnv

    logger.info(f"Creating environment from task_id: {task_id}")

    # Create config if not provided
    if config is None:
        config_kwargs = {}
        if bearer_token:
            config_kwargs["bearer_token"] = bearer_token
        if benchmark_base_url:
            config_kwargs["benchmark_url"] = benchmark_base_url
        if timeout_seconds:
            config_kwargs["default_timeout"] = float(timeout_seconds)

        config = Config(**config_kwargs)

    # Fetch task definition
    async with BenchmarkClient(
        base_url=str(config.benchmark_url),
        bearer_token=config.bearer_token,
        timeout=config.default_timeout,
    ) as client:
        task_def = await client.get_task_definition(task_id)

    # Create environment with initial file
    env = SpreadsheetEnv(
        initial_file_path=task_def.initial_file,
        config=config,
        spreadsheet_type=spreadsheet_type,
        session_id=session_id,
        use_proxy=use_proxy,
    )

    return env, task_def


async def get_task_info(
    task_id: str,
    config: Optional[Config] = None,
    benchmark_base_url: Optional[str] = None,
    bearer_token: Optional[str] = None,
    timeout_seconds: Optional[int] = None,
) -> TaskDefinition:
    """Fetch task definition without creating an environment.

    Args:
        task_id: Task ID to fetch
        config: Optional Config object
        (plus legacy parameters for backward compatibility)

    Returns:
        TaskDefinition with user_query, file_uploads, and initial_file
    """
    if config is None:
        config_kwargs = {}
        if bearer_token:
            config_kwargs["bearer_token"] = bearer_token
        if benchmark_base_url:
            config_kwargs["benchmark_url"] = benchmark_base_url
        if timeout_seconds:
            config_kwargs["default_timeout"] = float(timeout_seconds)

        config = Config(**config_kwargs)

    async with BenchmarkClient(
        base_url=str(config.benchmark_url),
        bearer_token=config.bearer_token,
        timeout=config.default_timeout,
    ) as client:
        return await client.get_task_definition(task_id)
