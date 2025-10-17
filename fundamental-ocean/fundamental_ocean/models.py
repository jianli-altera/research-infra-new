from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator

# ============================================================================
# DAO Models
# ============================================================================


class OceanModel(BaseModel):
    @field_validator("*", mode="before")
    def convert_all_datetimes(cls, value):
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class VerificationType(Enum):
    ACCURACY = "accuracy_verification"
    SPREADSHEET_BENCHMARK = "spreadsheet_benchmark_verification"
    ROOT_CAUSE = "root_cause_verification"
    PLACEMENT = "placement_verification"
    OVERWRITING = "overwriting_verification"
    HARDCODING = "hardcodes_verification"


class TaskRunStatusType(Enum):
    AGENT_RUNNING = "agent_running"
    AGENT_FAILED = "agent_failed"
    AGENT_CANCELLED = "agent_cancelled"
    VERIFICATION_RUNNING = "verification_running"
    VERIFICATION_FAILED = "verification_failed"
    VERIFICATION_CANCELLED = "verification_cancelled"
    COMPLETED = "completed"


class AgentTrace(OceanModel):
    agent_name: str  # verifier, shortcut, longcut
    trace_id: str | None = None  # Reference to the parent trace
    message_history: list[dict[str, Any]]
    langgraph_trace: Any | None = None
    tools: list[dict[str, Any]] | None = None
    model: str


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
    description: str | None = Field(default=None, alias="user_query")
    tags: list[str] | None = None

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

    agent_trace: AgentTrace | None = None
    output_files: list[str] | None = None
    code_execution_environment: str | None = None  # excel, spreadjs
    started_at: str | None = None
    ended_at: str | None = None
    duration_ms: float | None = None
    metadata: dict[str, Any] | None = (
        None  # share link, video file path, network trace, etc
    )
    execution_context: dict[str, Any] | None = (
        None  # shortcut deployment url, environment, version, etc
    )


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
    task_repeat_count: int
    verifier_repeat_counts_per_task_repeat: dict[VerificationType, int]


class BenchmarkRun(OceanModel):
    benchmark_run_id: str
    benchmark_type: str
    task_runs: list[TaskRun]
    agent_commit_id: str | None = None
    created_at: str
    updated_at: str
    metadata: dict[str, Any]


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
