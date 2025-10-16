"""Shared type definitions for CLI."""

from pathlib import Path
from typing import Optional
import typer  # type: ignore
from typing_extensions import Annotated

# Global options used across all commands
ProfileOption = Annotated[
    Optional[str],
    typer.Option("--profile", help="Configuration profile to use"),
]

ConfigOption = Annotated[
    Optional[Path],
    typer.Option("--config", help="Path to config file"),
]
