from abc import ABC
from datetime import datetime
from typing import Dict, List, Literal, Optional

from fundamental_ocean.models import TaskRun
from pydantic import BaseModel, Field, model_validator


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


# TODO: Deprecate
class StartBenchmarkRequest(BaseModel):
    tests: Optional[Dict[str, int]] = Field(
        default=None
    )  # Now optional - either tests or tags must be provided

    tags: Optional[List[str]] = Field(default=None)  # Tags to filter tests
    require_all_tags: bool = False  # If True, match ALL tags; if False, match ANY
    repeat_count: int = 1  # Default repeat count when using tags

    target_url: str
    pr_link: str = ""  # Optional PR link for tracking
    agent_commit_id: str = ""  # Optional git commit ID to checkout before running
    model: str = "claude-sonnet-4-5-20250929"
    agent_mode: Optional[str] = None  # Agent mode for benchmark testing
    large: bool = False  # Optional override for large N tasks
    num_verification_runs: int = 1
    programmatic_only: bool = (
        False  # If True, run only programmatic verification (skip agentic)
    )
    trigger_analysis: bool = False  # If True, run Kraken analysis after verification
    created_at: datetime | None = None
    existing_run_id: Optional[str] = None  # For reverification
    max_concurrent_sessions: Optional[int] = (
        None  # Max concurrent sessions per benchmark run
    )

    @model_validator(mode="after")
    def validate_tests_or_tags(self):
        """Ensure either tests or tags is provided, but not both (unless reverifying)"""
        # If existing_run_id is provided, we don't need tests or tags
        if self.existing_run_id:
            return self

        if self.tests is None and self.tags is None:
            raise ValueError("Either 'tests' or 'tags' must be provided")
        if self.tests is not None and self.tags is not None:
            raise ValueError(
                "Cannot provide both 'tests' and 'tags' - use one or the other"
            )
        return self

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


# TODO: Deprecate
class StartLongcutBenchmarkRequest(BaseModel):
    # obviously we need a timestamp
    timestamp: datetime

    # task dict either uses name or tags
    task_type: Literal["name", "tag"]

    # if tag: { comma_separated_tags: repeat_count }
    # comma_separated_tags is treated as an AND condition
    # this allows our system to be boolean complete for both AND and OR conditions
    tasks: Dict[str, int]
    vals: Dict[str, int]
    api_url: str = "https://automation.shortcut.ai"

    # if this is true, we assume the benchmark is already finished
    verify_only: Optional[bool] = False

    # if this is true, we increase the job size
    large: Optional[bool] = False

    # if true, run only programmatic verification (skip agentic)
    programmatic_only: Optional[bool] = False

    # if true, run Kraken analysis after verification
    trigger_analysis: Optional[bool] = False
