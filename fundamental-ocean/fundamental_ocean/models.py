from datetime import datetime
from enum import Enum
from typing import Any

from langchain_core.messages import (
    BaseMessage,
)
from pydantic import BaseModel, Field, field_serializer, field_validator

# ============================================================================
# DAO Models
# ============================================================================


class OceanModel(BaseModel):
    @field_validator("*", mode="before")
    def convert_all_datetimes(cls, value):
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class VerificationType(str, Enum):
    ACCURACY = "accuracy_verification"
    SPREADSHEET_BENCHMARK = "spreadsheet_benchmark_verification"
    ROOT_CAUSE = "root_cause_verification"
    PLACEMENT = "placement_verification"
    OVERWRITING = "overwriting_verification"
    HARDCODING = "hardcodes_verification"


class ExecutionStatus(str, Enum):
    AGENT_RUNNING = "agent_running"
    VERIFYING = "verifying"
    ANALYSING = "analysing"
    COMPLETED = "completed"
    INTERRUPTED = "interrupted"  # Agent didn't finish responding (incomplete execution)
    AGENT_FAILED = "agent_failed"
    VERIFICATION_FAILED = "verification_failed"
    ANALYSIS_FAILED = "analysis_failed"
    CANCELLED = "cancelled"
    NOT_STARTED = "not_started"

    @property
    def is_terminal(self) -> bool:
        """Check if the given status is a terminal state"""
        return self in {
            ExecutionStatus.COMPLETED,
            ExecutionStatus.INTERRUPTED,
            ExecutionStatus.AGENT_FAILED,
            ExecutionStatus.VERIFICATION_FAILED,
            ExecutionStatus.ANALYSIS_FAILED,
            ExecutionStatus.CANCELLED,
        }


class BenchmarkRunStatus(str, Enum):
    """Status types for benchmark runs"""

    RUNNING = "running"  # Run is actively executing tasks
    ANALYSING = "analysing"  # Run is being analyzed by Kraken
    COMPLETED = "completed"  # All tasks completed successfully
    FAILED = "failed"  # Run failed due to errors
    CANCELLED = "cancelled"  # Run was cancelled by user
    TIMEOUT = "timeout"  # Run timed out


class TaskStatus(str, Enum):
    """Status types for tasks (soft delete support)"""

    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


# ============================================================================
# Message Models - Using LangChain Core Messages
# ============================================================================

# We use LangChain's standard message types instead of custom implementations.
# This provides better compatibility with LangChain agents and tools.
# LangChain messages support:
# - SystemMessage: for system prompts and instructions
# - HumanMessage: for user/human input (maps to "user" role)
# - AIMessage: for assistant/AI responses with optional tool_calls
# - ToolMessage: for tool execution results with tool_call_id


class AgentTrace(OceanModel):
    agent_name: str  # verifier, shortcut, longcut
    trace_id: str | None = None  # Reference to the parent trace
    message_history: list[BaseMessage]  # List of LangChain message objects
    langgraph_trace: Any | None = None
    tools: list[dict[str, Any]] | None = None
    model: str

    @field_serializer("message_history")
    def serialize_message_history(self, value: list[Any]) -> list[dict[str, Any]]:
        """Serialize LangChain messages to dict format for database storage.

        Uses LangChain's native serialization format with 'type' field.
        """
        serialized = []
        for msg in value:
            if isinstance(msg, BaseMessage):
                # Use LangChain's native serialization
                serialized.append(msg.model_dump(exclude_none=True))
            elif isinstance(msg, dict):
                serialized.append(msg)
            else:
                # This shouldn't happen due to validator, but handle gracefully
                serialized.append({})
        return serialized


class VerificationResult(OceanModel):
    verification_id: str  # e.g., "verification_0"
    trace_id: str | None = None  # Reference to the parent trace
    task_id: str  # e.g., "Task_35"
    benchmark_run_id: str  # e.g., "benchmark_20250905_173344_986a1a5c"
    type: VerificationType | str | None = (
        None  # human, agent, programmatic TODO: Update and remove str
    )
    score: float | None = None
    reason: str | None = None
    output_files: list[str] | None = None
    verifier_trace: AgentTrace | None = None
    started_at: str | None = None
    ended_at: str | None = None
    duration_ms: float | None = None
    metadata: dict[str, Any] | None = None


class Task(OceanModel):
    task_id: str | None = None
    uuid: str | None = None
    description: str | None = Field(default=None, alias="user_query")
    tags: list[str] | None = None
    status: TaskStatus | None = None

    # TODO: Update all code to expect plural initial_files and reference_data_files and remove the str option
    initial_files: str | list[str] | None = Field(default=None, alias="initial_file")
    reference_data_files: str | list[str] | None = Field(
        default=None, alias="reference_file"
    )
    golden_files: list[str] | None = Field(default=None, alias="golden_file")
    extracted_ranges: list[str] | None = Field(default=None)
    golden_query_hash: str | None = Field(default=None)
    golden_query: str | None = None
    golden_diff: str | None = None
    source: str | None = None  # snorkel, richard
    created_at: str | None = None
    updated_at: str | None = None
    metadata: dict[str, Any] | None = None
    split: str | None = None  # train, test
    # Additional fields from database not in original model
    verifiers_dict: dict[str, Any] | None = None
    supplementary_files: list[str] | None = None
    verification_script_path: str | None = None

    model_config = {"populate_by_name": True}


class BaseExecution(OceanModel):
    """Base class for all execution types"""

    agent_traces: list[AgentTrace] | None = None  # Multiple agent traces per execution
    output_files: list[str] | None = None
    code_execution_environment: str | None = None  # excel, spreadjs
    started_at: str | None = None
    ended_at: str | None = None
    duration_ms: float | None = None
    status: ExecutionStatus | None = None  # Execution lifecycle status
    status_reason: str | None = (
        None  # Human-readable explanation (especially for failures)
    )
    metadata: dict[str, Any] | None = (
        None  # share link, video file path, network trace, etc
    )
    execution_context: dict[str, Any] | None = (
        None  # shortcut deployment url, environment, version, etc
    )

    @field_validator("status", mode="before")
    @classmethod
    def deserialize_status(cls, value: Any) -> ExecutionStatus | None:
        """Deserialize status string from database to ExecutionStatus enum."""
        if value is None:
            return None
        if isinstance(value, ExecutionStatus):
            return value
        if isinstance(value, str):
            # Convert string to ExecutionStatus enum
            try:
                return ExecutionStatus(value)
            except ValueError:
                # If invalid status value, return None rather than raising
                return None
        return None

    @field_serializer("status")
    def serialize_status(self, status: ExecutionStatus | None, _info) -> str | None:
        """Serialize ExecutionStatus enum to string value for database."""
        if status is None:
            return None
        return status.value


class UserExecution(BaseExecution):
    """Execution created by users directly"""

    initial_files: list[str]  # User-provided initial files
    source: str = Field(default="user")


class BenchmarkExecution(BaseExecution):
    """Execution created from benchmark task execution"""

    benchmark_run_id: str  # From task.json: request_id
    task_id: str  # From task.json: task_id (e.g., "Task_35_run_1")
    verification_ids: list[str] | None = (
        None  # ["verification_0", "verification_1", "verification_2"]
    )
    source: str = Field(default="benchmark")


class ExecutionAnalysis(OceanModel):
    """Analysis of an execution"""

    benchmark_run_id: str | None = None  # From BenchmarkExecution: benchmark_run_id
    task_id: str | None = None  # From task.json: task_id (e.g., "Task_35_run_1")
    trace_ids: list[str] | None = (
        None  # From BaseExecution: AgentTrace: trace_id for BaseExecution
    )
    created_at: str
    updated_at: str
    analysis: str = Field(default="")


class TaskRun(OceanModel):
    task_id: str
    task_uuid: str | None = (
        None  # UUID of task at benchmark time (for historical lookups)
    )
    task_repeat_count: int
    verifier_repeat_counts_per_task_repeat: dict[VerificationType, int]

    @field_serializer("verifier_repeat_counts_per_task_repeat")
    def serialize_verifier_counts(
        self, value: dict[VerificationType, int]
    ) -> dict[str, int]:
        """Serialize VerificationType enum keys to their string values."""
        return {verif_type.value: count for verif_type, count in value.items()}


class BenchmarkRun(OceanModel):
    benchmark_run_id: str
    task_runs: dict[str, TaskRun]  # task_id -> TaskRun
    agent_server_url: str | None = None
    description: str | None = None
    agent_commit_id: str | None = None
    api_url: str | None = None
    created_at: str | None = None  # Set automatically by database
    updated_at: str | None = None  # Set automatically by database
    metadata: dict[str, Any] | None = None
    status: BenchmarkRunStatus | None = None
    status_by_execution_id: dict[str, ExecutionStatus] | None = None

    @field_serializer("task_runs")
    def serialize_task_runs(self, value: dict[str, TaskRun]) -> dict[str, dict]:
        """Serialize TaskRun objects to dictionaries."""
        return {task_id: task_run.model_dump() for task_id, task_run in value.items()}


class RepoData(OceanModel):
    repo_name: str
    repo_url: str
    repo_commit: str
    repo_commit_timestamp: str
    commit_author_name: str | None = None
    commit_author_email: str | None = None
    commit_message: str | None = None
    base_branch: str | None = None  # Branch that this commit was merged into
    tags: list[str] | None = None
    # Additional metadata for repo-specific fields
    metadata: dict[str, Any] | None = None


# ============================================================================
# API Models
# ============================================================================


class TaskResponse(Task):
    pass


class VerificationResultResponse(VerificationResult):
    pass


class BenchmarkExecutionResponse(BenchmarkExecution):
    id: str
    verifications: list[VerificationResultResponse] | None = (
        None  # Full verification results
    )
    # Verification statistics from database aggregation
    avg_verification_score: float | None = None
    verification_count: int | None = None
    min_verification_score: float | None = None
    max_verification_score: float | None = None
    # Execution analyses
    execution_analyses: list[ExecutionAnalysis] | None = None


class UserExecutionResponse(UserExecution):
    id: str
    execution_analyses: ExecutionAnalysis | None = None


class ExecutionAnalysisResponse(ExecutionAnalysis):
    pass


# ============================================================================
# Benchmark Run Models
# ============================================================================


class ScoreStats(OceanModel):
    """Statistics for verification scores of a specific type"""

    avg: float
    min: float
    max: float
    count: int  # Number of verifications


class TaskScoreDetail(OceanModel):
    """Score details for a specific task within a benchmark run"""

    task_id: str
    avg_programmatic_score: float | None = None  # Overall avg across all types
    score_stats_by_type: dict[str, ScoreStats] | None = None

    @field_serializer("score_stats_by_type")
    def serialize_score_stats(
        self, value: dict[str, ScoreStats] | None
    ) -> dict[str, dict] | None:
        """Serialize ScoreStats objects to dictionaries."""
        if value is None:
            return None
        return {type_name: stats.model_dump() for type_name, stats in value.items()}


class BenchmarkRunResponse(BenchmarkRun):
    """Response model for benchmark run with additional computed fields"""

    completion_percentage: float | None = None
    estimated_completion_time: str | None = None
    execution_summary: dict[ExecutionStatus, int] | None = None
    total_executions: int | None = None
    # Programmatic score fields
    avg_programmatic_score: float | None = None
    score_stats_by_type: dict[str, ScoreStats] | None = None
    task_score_details: dict[str, TaskScoreDetail] | None = None

    @field_serializer("score_stats_by_type")
    def serialize_score_stats(
        self, value: dict[str, ScoreStats] | None
    ) -> dict[str, dict] | None:
        """Serialize ScoreStats objects to dictionaries."""
        if value is None:
            return None
        return {type_name: stats.model_dump() for type_name, stats in value.items()}

    @field_serializer("task_score_details")
    def serialize_task_score_details(
        self, value: dict[str, TaskScoreDetail] | None
    ) -> dict[str, dict] | None:
        """Serialize TaskScoreDetail objects to dictionaries."""
        if value is None:
            return None
        return {task_id: detail.model_dump() for task_id, detail in value.items()}
