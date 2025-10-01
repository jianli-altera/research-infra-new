"""Main CLI application setup.

This module wires together all the CLI subcommands from their respective modules.
"""

import typer

from tools.orchestrator_replay.cli.artifact_commands import artifact_app
from tools.orchestrator_replay.cli.notebook_commands import run_app
from tools.orchestrator_replay.cli.session_commands import session_app

# Create main app
app = typer.Typer(
    name="orch-replay",
    help="CLI tool for managing orchestrator replay sessions, running notebooks, and downloading artifacts.",
    no_args_is_help=True,
)

# Register subcommands
app.add_typer(session_app, name="session")
app.add_typer(run_app, name="run")
app.add_typer(artifact_app, name="artifact")


def main():
    """Entry point for the CLI."""
    app()


if __name__ == "__main__":
    main()
