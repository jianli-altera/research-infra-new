"""Generator-based execution architecture for orchestrator replay.

This package provides a flexible generator-based architecture for driving
execution loops. Users can implement their own generators to customize
how code is generated and executed.
"""

from tools.orchestrator_replay.generators.base import (
    ExecutionContext,
    ExecutionGenerator,
    ExecutionStep,
)
from tools.orchestrator_replay.generators.code_list import CodeListGenerator
from tools.orchestrator_replay.generators.interactive import InteractiveGenerator
from tools.orchestrator_replay.generators.notebook import NotebookReplayGenerator

__all__ = [
    # Base classes
    "ExecutionStep",
    "ExecutionContext",
    "ExecutionGenerator",
    # Generator implementations
    "CodeListGenerator",
    "InteractiveGenerator",
    "NotebookReplayGenerator",
]
