from abc import ABC
from typing import Dict, List, Optional

from fundamental_ocean.models import TaskRun
from pydantic import BaseModel, model_validator
from shortcut_sdk.client import EnvironmentType


# Pydantic types for the API
class _StartBenchmarkRunRequest(BaseModel, ABC):
    agent_server_url: str
    api_url: str
    model: str = "claude-sonnet-4-5-20250929"
    bypass_rate_limit: bool = False
    description: Optional[str] = None
    agent_commit_id: str = ""
    trigger_analysis: bool = False
    max_concurrent_sessions: Optional[int] = None
    timeout_minutes: int = 30
    environment_type: EnvironmentType = "spreadjs"  # "spreadjs" or "excel"

    @model_validator(mode="after")
    def validate_model(self):
        """Ensure only claude-sonnet-4-5-20250929 is used"""
        allowed_model = "claude-sonnet-4-5-20250929"
        if self.model != allowed_model:
            raise ValueError(
                f"Only {allowed_model} is currently supported. Received: {self.model}"
            )
        return self

    @model_validator(mode="after")
    def validate_max_concurrent_sessions(self):
        """Ensure max_concurrent_sessions is None or a positive integer (>= 1)"""
        if (
            self.max_concurrent_sessions is not None
            and self.max_concurrent_sessions < 1
        ):
            raise ValueError(
                f"max_concurrent_sessions must be None (unlimited) or a positive integer >= 1. "
                f"Received: {self.max_concurrent_sessions}"
            )
        return self

    @model_validator(mode="after")
    def validate_timeout_minutes(self):
        """Ensure timeout_minutes is between 1 and 120"""
        if self.timeout_minutes < 1 or self.timeout_minutes > 120:
            raise ValueError(
                f"timeout_minutes must be between 1 and 120. "
                f"Received: {self.timeout_minutes}"
            )
        return self


class StartBenchmarkRunByTagsRequest(_StartBenchmarkRunRequest):
    tags: List[str]
    require_all_tags: bool = False
    task_repeat_count: int = 1
    verifier_repeat_counts_per_task_repeat: Optional[Dict[str, int]] = None


class StartBenchmarkRunByTaskIdsRequest(_StartBenchmarkRunRequest):
    task_runs: Dict[str, TaskRun]
