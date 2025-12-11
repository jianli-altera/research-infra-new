from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from fastapi import Request
from pydantic import BaseModel


class TaskDefinition(BaseModel):
    """Structure for individual task context"""

    request_id: str  # benchmark request id
    original_task_id: str  # original task id
    task_description: str

    task_id: str  # task id for this specific run
    trial_number: int  # trial number of this specific run
    num_verification_runs: int  # number of verification trials for this run

    spreadsheet_template_file: str
    reference_data_files: List[str]
    model: str
    tags: List[str] = []
    agent_commit_id: Optional[str] = None  # Git commit ID to checkout before running
    agent_mode: Optional[str] = None  # Agent mode for benchmark testing

    # Benchmark specific fields
    golden_file: Optional[str] = None
    golden_query: Optional[str] = None
    golden_diff: Optional[str] = None

    verification_script_path: Optional[str] = None
    programmatic_only: bool = (
        False  # If True, run only programmatic verification (skip agentic)
    )
    trigger_analysis: bool = False  # If True, run Kraken analysis after verification


class ScoreDataPoint(TaskDefinition):
    """Benchmark score data point that extends TaskDefinition"""

    score: float  # The benchmark score (0-10)
    timestamp: Any  # Can be datetime or string
    metadata: dict = {}  # Additional metadata

    annotated_output_file: Optional[str] = None
    verifier_run_number: int  # Which run of the verifier for this task run
    execution_time_ms: Optional[int] = None
    target_url: Optional[str] = None
    golden_reason: Optional[str] = None


class QuestionOption(BaseModel):
    """Structure for a single answer option in a clarifying question"""

    text: str
    isDefault: bool
    requiresUserInput: bool


class ClarifyingQuestion(BaseModel):
    """Structure for a single clarifying question"""

    questionText: str
    options: List[QuestionOption]


class ClarifyingQuestions(BaseModel):
    """Structure for clarifying questions response"""

    clarifyingQuestions: List[ClarifyingQuestion]
    additionalNeeds: str | None = None


class ShortcutRunnerResult(BaseModel):
    """Result from ShortcutRunner.run() method"""

    success: bool
    output_file: Optional[str]
    total_time_ms: float
    error: Optional[str]
    conversation_parts: List[Dict[str, Any]]  # Changed from str to List[Dict]
    share_link: Optional[str] = None
    video_file: Optional[str] = None  # Only present if video recording is enabled
    modal_volume_url: Optional[str] = None  # URL to Modal volume for this session

    # Observability
    network_trace: Optional[List[dict]] = None  # Network request/response trace
    golden_score: Optional[float] = None  # Score from golden validation (0-10)
    golden_reason: Optional[str] = None  # Brief explanation for the score
    console_errors: Optional[List[str]] = (
        None  # All console errors encountered during run
    )
    vercel_loop_timings: Optional[List[Dict[str, Any]]] = None
    selected_tool_definitions: Optional[List[Dict[str, Any]]] = (
        None  # Tool definitions selected for this query
    )
    session_id: Optional[str] = None


# Abstract Base Classes
class EventProcessor(ABC):
    @abstractmethod
    async def process_event(
        self, event: Request
    ) -> tuple[List[TaskDefinition], ClarifyingQuestions | None]:
        pass

    @abstractmethod
    async def report_task(self, task_id: str):
        pass
