"""Pydantic models for v1 API endpoints."""

from typing import Any, Dict, List, Optional

from fundamental_ocean.models import ExecutionStatus, ScoreStats, TaskScoreDetail
from pydantic import BaseModel, Field


class BenchmarkRunBase(BaseModel):
    """Base model for benchmark run responses with common fields."""

    benchmark_run_id: str = Field(..., description="Unique benchmark run ID")
    status: str = Field(..., description="Overall run status")
    created_at: Optional[str] = Field(
        None, description="Creation timestamp (ISO format)"
    )
    updated_at: Optional[str] = Field(
        None, description="Last update timestamp (ISO format)"
    )
    agent_commit_id: Optional[str] = Field(
        None, description="Git commit ID of the agent"
    )
    description: Optional[str] = Field(None, description="Run description")
    created_by: Optional[str] = Field(None, description="Username who created the run")
    total_executions: int = Field(
        0, description="Total number of executions (sum of task_repeat_count)"
    )
    execution_summary: Dict[ExecutionStatus, int] = Field(
        default_factory=dict,
        description="Map of ExecutionStatus to count of executions in that status",
    )
    avg_programmatic_score: Optional[float] = Field(
        None,
        description="Overall average programmatic score across all verification types and tasks (filters out scores < 0 or > 10)",
    )
    score_stats_by_type: Optional[Dict[str, ScoreStats]] = Field(
        None,
        description="Score statistics broken down by verification type (e.g., accuracy_verification, root_cause_verification)",
    )


class BenchmarkRunListResponse(BaseModel):
    """Paginated benchmark run list response."""

    runs: List[BenchmarkRunBase] = Field(
        default_factory=list, description="List of benchmark runs"
    )
    total: int = Field(..., description="Total number of runs matching filters")
    page: int = Field(..., description="Current page number (1-indexed)")
    page_size: int = Field(..., description="Number of items per page")
    has_more: bool = Field(..., description="Whether there are more pages")


class TaskRunDetail(BaseModel):
    """Task run detail within a benchmark run."""

    task_id: str = Field(..., description="Task ID")
    status: Optional[str] = Field(None, description="Task status")
    execution_id: Optional[str] = Field(None, description="Execution ID")
    trial_number: Optional[int] = Field(None, description="Trial number")
    metadata: Optional[Dict[str, Any]] = Field(
        default_factory=dict, description="Additional task metadata"
    )


class BenchmarkRunDetail(BenchmarkRunBase):
    """Detailed benchmark run response model."""

    agent_server_url: Optional[str] = Field(None, description="Agent server URL")
    api_url: Optional[str] = Field(None, description="API URL used for the run")
    task_runs: Dict[str, Any] = Field(
        default_factory=dict, description="Map of task_id to task run details"
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict, description="Additional benchmark metadata"
    )
    status_by_execution_id: Optional[Dict[str, str]] = Field(
        None, description="Execution status by execution ID"
    )
    task_score_details: Optional[Dict[str, TaskScoreDetail]] = Field(
        None,
        description="Per-task score breakdown with averages and stats by verification type",
    )
    analysis: Optional[str] = Field(
        None, description="Summary analysis for the benchmark run"
    )


class CreatorsListResponse(BaseModel):
    """Response model for list of creators."""

    creators: List[str] = Field(
        default_factory=list,
        description="List of unique usernames who have created benchmark runs",
    )


class AgentServerUrlsListResponse(BaseModel):
    """Response model for list of agent server URLs."""

    agent_server_urls: List[str] = Field(
        default_factory=list,
        description="List of unique agent server URLs from benchmark runs",
    )


class TaskExecutionDetail(BaseModel):
    """Detailed execution information for a specific task in a benchmark run."""

    benchmark_run_id: str = Field(..., description="Benchmark run ID")
    task_id: str = Field(..., description="Task ID")
    task_description: Optional[str] = Field(
        None, description="Task description/user query"
    )
    task_tags: Optional[List[str]] = Field(None, description="Task tags")
    task_source: Optional[str] = Field(
        None, description="Task source (e.g., snorkel, richard)"
    )
    task_repeat_count: int = Field(
        ..., description="Number of times this task was executed"
    )
    verifier_repeat_counts: Dict[str, int] = Field(
        default_factory=dict, description="Map of verifier name to repeat count"
    )
    executions: List[Dict[str, Any]] = Field(
        default_factory=list, description="List of execution details"
    )
    execution_summary: Dict[str, int] = Field(
        default_factory=dict, description="Count of executions by status"
    )
    avg_verification_score: Optional[float] = Field(
        None, description="Average verification score across all executions"
    )
    min_verification_score: Optional[float] = Field(
        None, description="Minimum verification score"
    )
    max_verification_score: Optional[float] = Field(
        None, description="Maximum verification score"
    )
    earliest_execution_start: Optional[str] = Field(
        None, description="Earliest execution start time (ISO format)"
    )
    latest_execution_end: Optional[str] = Field(
        None, description="Latest execution end time (ISO format)"
    )
    total_duration_ms: Optional[float] = Field(
        None, description="Total duration across all executions in milliseconds"
    )
    agent_commit_id: Optional[str] = Field(
        None, description="Git commit ID of the agent"
    )
    agent_server_url: Optional[str] = Field(None, description="Agent server URL")
    analysis: Optional[str] = Field(
        None, description="Analysis for this task execution"
    )


class TaskBase(BaseModel):
    """Base task model with common fields shared between list and detail responses."""

    task_id: str = Field(..., description="Unique task ID")
    description: Optional[str] = Field(None, description="Task description/user query")
    tags: List[str] = Field(
        default_factory=list, description="Task tags for categorization"
    )
    created_at: Optional[str] = Field(
        None, description="Creation timestamp (ISO format)"
    )
    updated_at: Optional[str] = Field(
        None, description="Last update timestamp (ISO format)"
    )


class TaskListItem(TaskBase):
    """Task model for list responses with minimal fields."""

    # Inherits: task_id, description, tags, created_at, updated_at
    pass


class TaskDetail(TaskBase):
    """Detailed task response model for v1 /tasks/{taskId} endpoint."""

    # Inherits: task_id, description, tags, created_at, updated_at
    source: Optional[str] = Field(
        None, description="Task source (e.g., longcut, shortcut)"
    )
    split: Optional[str] = Field(None, description="Data split (train, test, val)")
    initial_files: List[str] = Field(
        default_factory=list, description="Initial input files (GCS/S3 URLs)"
    )
    reference_data_files: List[str] = Field(
        default_factory=list,
        description="Reference/expected output files (GCS/S3 URLs)",
    )
    golden_files: List[str] = Field(
        default_factory=list, description="Golden files for verification"
    )
    extracted_ranges: Optional[List[str]] = Field(
        None, description="Extracted ranges from files"
    )
    golden_query_hash: Optional[str] = Field(None, description="Hash of golden query")
    golden_query: Optional[str] = Field(None, description="Golden query string")
    golden_diff: Optional[str] = Field(None, description="Golden diff string")
    metadata: Dict[str, Any] = Field(
        default_factory=dict, description="Additional task metadata"
    )
    verifiers_dict: Optional[Dict[str, Any]] = Field(
        None, description="Verifier configuration"
    )
    supplementary_files: Optional[List[str]] = Field(
        None, description="Additional supplementary files"
    )
    verification_script_path: Optional[str] = Field(
        None, description="Path to verification script"
    )


class TaskListResponse(BaseModel):
    """Paginated task list response.

    Uses has_more for pagination instead of total count to avoid expensive COUNT(*) queries.
    """

    tasks: List[TaskListItem] = Field(default_factory=list, description="List of tasks")
    page: int = Field(..., description="Current page number (1-indexed)")
    page_size: int = Field(..., description="Number of items per page")
    has_more: bool = Field(..., description="Whether there are more pages")
