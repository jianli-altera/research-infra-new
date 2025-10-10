"""Code list generator for executing predefined code snippets."""

from typing import Any, Dict, Generator

from tools.orchestrator_replay.generators.base import (
    ExecutionContext,
    ExecutionGenerator,
    ExecutionStep,
)


class CodeListGenerator(ExecutionGenerator):
    """Generator that executes a predefined list of code snippets."""

    def __init__(self, code_snippets: list[str], step_prefix: str = "snippet"):
        """Initialize with a list of code snippets.

        Args:
            code_snippets: List of code strings to execute.
            step_prefix: Prefix for step IDs.
        """
        self.code_snippets = code_snippets
        self.step_prefix = step_prefix

    def generate_steps(
        self, context: ExecutionContext
    ) -> Generator[ExecutionStep, Dict[str, Any], None]:
        """Generate steps for each code snippet."""
        for i, code in enumerate(self.code_snippets):
            if not code.strip():
                continue

            print(f"⚡ Executing {self.step_prefix} {i + 1}")

            step = ExecutionStep(
                content=code,
                step_id=f"{self.step_prefix}_{i}",
                metadata={
                    "snippet_index": i,
                    "total_snippets": len(self.code_snippets),
                },
            )

            result = yield step
            context.last_result = result
            context.executed_steps += 1
