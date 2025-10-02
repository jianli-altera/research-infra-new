"""Common utilities for CLI commands."""

from rich.console import Console
from rich.table import Table
from rich import box


# Shared console instance
console = Console()


def create_table(title: str) -> Table:
    """Create a consistent rich table with standard styling."""
    return Table(
        title=title,
        show_header=True,
        header_style="bold cyan",
        box=box.SIMPLE,
        padding=(0, 1),
        expand=True,
    )
