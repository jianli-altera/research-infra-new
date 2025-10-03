"""Notebook-based generator for replaying Jupyter notebooks."""

import json
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional

from tools.orchestrator_replay.generators.base import (
    ExecutionContext,
    ExecutionGenerator,
    ExecutionStep,
)


class NotebookReplayGenerator(ExecutionGenerator):
    """Generator that replays a Jupyter notebook cell by cell."""

    def __init__(
        self,
        notebook_path: Path,
        start_cell: int = 0,
        end_cell: Optional[int] = None,
        skip_markdown: bool = True,
        stop_on_end: bool = False,
    ):
        """Initialize the notebook replay generator.

        Args:
            notebook_path: Path to the .ipynb file.
            start_cell: Starting cell index (0-based).
            end_cell: Ending cell index (inclusive, None for all cells).
            skip_markdown: Whether to skip markdown cells.
            stop_on_end: Whether to stop when encountering 'should_continue: end'.
        """
        self.notebook_path = notebook_path
        self.start_cell = start_cell
        self.end_cell = end_cell
        self.skip_markdown = skip_markdown
        self.stop_on_end = stop_on_end
        self._cells = None

    def _parse_notebook(self) -> List[Dict[str, Any]]:
        """Parse a Jupyter notebook and extract cells.

        Returns:
            List of cell dictionaries with content and metadata
        """
        try:
            with open(self.notebook_path, encoding="utf-8") as f:
                notebook_data = json.load(f)
        except Exception as e:
            print(f"❌ Failed to read notebook {self.notebook_path}: {e}")
            return []

        cells = notebook_data.get("cells", [])
        parsed_cells = []

        for i, cell in enumerate(cells):
            cell_type = cell.get("cell_type", "code")
            source = cell.get("source", [])

            # Join source lines into a single string with proper line breaks
            if isinstance(source, list):
                content = "\n".join(source)
            else:
                content = source

            parsed_cells.append(
                {
                    "index": i,
                    "cell_type": cell_type,
                    "content": content,
                    "metadata": cell.get("metadata", {}),
                    "execution_count": cell.get("execution_count"),
                }
            )

        return parsed_cells

    def on_start(self, context: ExecutionContext) -> None:
        """Parse the notebook on start."""
        print(f"📖 Parsing notebook: {self.notebook_path}")
        self._cells = self._parse_notebook()
        if not self._cells:
            raise ValueError("No cells found in notebook")

        print(f"Found {len(self._cells)} cells")

        # Determine cell range
        if self.end_cell is None:
            self.end_cell = len(self._cells) - 1
        else:
            self.end_cell = min(self.end_cell, len(self._cells) - 1)
        self.start_cell = max(self.start_cell, 0)
        self.end_cell = max(self.start_cell, self.end_cell)

        print(f"Will execute cells {self.start_cell} to {self.end_cell}")
        if self.skip_markdown:
            print("Skipping markdown cells")

    def generate_steps(
        self, context: ExecutionContext
    ) -> Generator[ExecutionStep, Dict[str, Any], None]:
        """Generate steps for each notebook cell."""
        for i in range(self.start_cell, self.end_cell + 1):
            cell = self._cells[i]
            cell_type = cell["cell_type"]
            content = cell["content"].strip()

            # Skip empty cells
            if not content:
                print(f"📝 Cell {i}: Empty cell, skipping")
                continue

            # Skip markdown cells if requested
            if self.skip_markdown and cell_type == "markdown":
                print(f"📝 Cell {i}: Markdown cell, skipping")
                continue

            print(f"⚡ Cell {i} ({cell_type}): Executing...")

            # Show preview of cell content
            content_preview = content[:100].replace("\n", "\\n")
            if len(content) > 100:
                content_preview += "..."
            print(f"   Content: {content_preview}")

            # Yield the execution step
            step = ExecutionStep(
                content=content,
                step_id=f"cell_{i}",
                metadata={
                    "cell_index": i,
                    "cell_type": cell_type,
                    "notebook_path": str(self.notebook_path),
                },
            )

            # Execute and get result
            result = yield step

            # Update context
            context.last_result = result
            context.executed_steps += 1

    def should_stop_early(
        self, context: ExecutionContext, result: Dict[str, Any]
    ) -> bool:
        """Check if we should stop early based on notebook output."""
        if not self.stop_on_end:
            return False

        if result.get("success") and result.get("result", {}).get("stdout"):
            stdout = result["result"]["stdout"].lower()
            if "should_continue: end" in stdout:
                print("🔚 Detected should_continue: end; stopping early by request")
                return True

        return False
