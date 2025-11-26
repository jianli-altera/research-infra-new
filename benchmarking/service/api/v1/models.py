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
    uuid: Optional[str] = Field(None, description="Unique UUID for task")
    description: Optional[str] = Field(None, description="Task description/user query")
    tags: List[str] = Field(
        default_factory=list, description="Task tags for categorization"
    )
    status: Optional[str] = Field(None, description="Task status (ACTIVE or INACTIVE)")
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
    initial_files: List[str] = Field(
        default_factory=list, description="Initial input files"
    )
    golden_files: List[str] = Field(
        default_factory=list, description="Golden/expected output files"
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict, description="Additional task metadata"
    )
    supplementary_files: Optional[List[str]] = Field(
        None, description="Additional supplementary files"
    )


class TaskListResponse(BaseModel):
    """Paginated task list response.

    Uses has_more for pagination instead of total count to avoid expensive COUNT(*) queries.
    """

    tasks: List[TaskListItem] = Field(default_factory=list, description="List of tasks")
    page: int = Field(..., description="Current page number (1-indexed)")
    page_size: int = Field(..., description="Number of items per page")
    has_more: bool = Field(..., description="Whether there are more pages")


# TaskCreate and TaskUpdate models removed - v1 endpoints use multipart/form-data with file uploads


class DeleteBenchmarkRunResponse(BaseModel):
    """Response model for delete benchmark run endpoint."""

    benchmark_run_id: str = Field(
        ..., description="The benchmark run ID that was deleted"
    )
    status: str = Field(..., description="New status of the benchmark run")
    cancelled_executions: int = Field(
        0, description="Number of executions marked as cancelled"
    )
    cancelled_functions: int = Field(
        0, description="Number of Modal functions cancelled"
    )
    message: str = Field(..., description="Human-readable result message")
