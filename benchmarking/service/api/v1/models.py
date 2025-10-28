"""Pydantic models for v1 API endpoints."""

from typing import Any, Dict, List, Optional

from fundamental_ocean.models import ExecutionStatus
from pydantic import BaseModel, Field


class BenchmarkRunListItem(BaseModel):
    """Benchmark run list item response model."""

    benchmark_run_id: str = Field(..., description="Unique benchmark run ID")
    status: str = Field(..., description="Overall run status")
    created_at: Optional[str] = Field(None, description="Creation timestamp (ISO format)")
    updated_at: Optional[str] = Field(None, description="Last update timestamp (ISO format)")
    agent_commit_id: Optional[str] = Field(None, description="Git commit ID of the agent")
    description: Optional[str] = Field(None, description="Run description")
    created_by: Optional[str] = Field(None, description="Username who created the run")
    total_executions: int = Field(0, description="Total number of executions (sum of task_repeat_count)")
    execution_summary: Dict[ExecutionStatus, int] = Field(
        default_factory=dict,
        description="Map of ExecutionStatus to count of executions in that status",
    )


class BenchmarkRunListResponse(BaseModel):
    """Paginated benchmark run list response."""

    runs: List[BenchmarkRunListItem] = Field(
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


class BenchmarkRunDetail(BaseModel):
    """Detailed benchmark run response model."""

    benchmark_run_id: str = Field(..., description="Unique benchmark run ID")
    status: str = Field(..., description="Overall run status")
    created_at: Optional[str] = Field(None, description="Creation timestamp (ISO format)")
    updated_at: Optional[str] = Field(None, description="Last update timestamp (ISO format)")
    agent_commit_id: Optional[str] = Field(None, description="Git commit ID of the agent")
    agent_server_url: Optional[str] = Field(None, description="Agent server URL")
    api_url: Optional[str] = Field(None, description="API URL used for the run")
    description: Optional[str] = Field(None, description="Run description")
    created_by: Optional[str] = Field(None, description="Username who created the run")
    task_runs: Dict[str, Any] = Field(
        default_factory=dict, description="Map of task_id to task run details"
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict, description="Additional benchmark metadata"
    )
    status_by_execution_id: Optional[Dict[str, str]] = Field(
        None, description="Execution status by execution ID"
    )
    total_executions: int = Field(0, description="Total number of executions (sum of task_repeat_count)")
    execution_summary: Dict[ExecutionStatus, int] = Field(
        default_factory=dict,
        description="Map of ExecutionStatus to count of executions in that status",
    )
