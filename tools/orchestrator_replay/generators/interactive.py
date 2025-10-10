"""Interactive generator for user-driven code execution."""

from typing import Any, Dict, Generator

from tools.orchestrator_replay.generators.base import (
    ExecutionContext,
    ExecutionGenerator,
    ExecutionStep,
)


class InteractiveGenerator(ExecutionGenerator):
    """Generator that prompts the user for code input at each step."""

    def __init__(self, max_steps: int = 10):
        """Initialize the interactive generator.

        Args:
            max_steps: Maximum number of steps to allow.
        """
        self.max_steps = max_steps

    def generate_steps(
        self, context: ExecutionContext
    ) -> Generator[ExecutionStep, Dict[str, Any], None]:
        """Generate steps by prompting the user."""
        step_count = 0

        while step_count < self.max_steps:
            print(f"\n=== Step {step_count + 1} ===")
            print("Enter code to execute (empty line to finish, 'quit' to exit):")

            lines = []
            while True:
                try:
                    line = input("> " if not lines else "  ")
                    if line.lower() == "quit":
                        return
                    if not line and lines:
                        break
                    lines.append(line)
                except (EOFError, KeyboardInterrupt):
                    return

            if not lines:
                break

            content = "\n".join(lines)
            step = ExecutionStep(
                content=content,
                step_id=f"interactive_{step_count}",
                metadata={"step_number": step_count + 1},
            )

            result = yield step
            context.last_result = result
            context.executed_steps += 1
            step_count += 1
