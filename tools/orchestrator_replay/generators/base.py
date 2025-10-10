"""Base classes for the generator-based execution architecture."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Generator, Optional


@dataclass
class ExecutionStep:
    """Represents a single execution step."""

    content: str
    """The code content to execute."""

    step_id: str
    """Unique identifier for this step (e.g., 'cell_0', 'iteration_5')."""

    metadata: Dict[str, Any]
    """Additional metadata about this step (e.g., cell_type, description)."""


@dataclass
class ExecutionContext:
    """Context passed to generators containing execution state."""

    task_id: str
    """The task ID for the sandbox."""

    run_id: str
    """The run ID for the sandbox."""

    executed_steps: int = 0
    """Number of steps executed so far."""

    last_result: Optional[Dict[str, Any]] = None
    """Result from the last executed step."""

    user_data: Dict[str, Any] = None
    """User-defined data that persists across steps."""

    def __post_init__(self):
        if self.user_data is None:
            self.user_data = {}


class ExecutionGenerator(ABC):
    """Abstract base class for execution generators.

    Generators define how to produce a sequence of execution steps.
    They can be stateful and reactive to execution results.
    """

    @abstractmethod
    def generate_steps(
        self, context: ExecutionContext
    ) -> Generator[ExecutionStep, Dict[str, Any], None]:
        """Generate execution steps.

        This is a generator function that yields ExecutionStep objects.
        After each step is executed, the execution result is sent back
        via generator.send().

        Args:
            context: The execution context containing task/run IDs and state.

        Yields:
            ExecutionStep: The next step to execute.

        Receives (via send()):
            Dict[str, Any]: Result from executing the previous step.
        """
        pass

    def on_start(self, context: ExecutionContext) -> None:
        """Called before starting execution. Override for setup logic."""
        pass

    def on_finish(self, context: ExecutionContext, success: bool) -> None:
        """Called after execution completes. Override for cleanup logic."""
        pass

    def should_stop_early(
        self, context: ExecutionContext, result: Dict[str, Any]
    ) -> bool:
        """Called after each step to check if execution should stop early.

        Args:
            context: Current execution context.
            result: Result from the last executed step.

        Returns:
            True if execution should stop, False to continue.
        """
        return False
