"""Ocean CLI - Main entry point."""

import sys
import typer  # type: ignore

from fundamental_ocean.cli import (
    commands_db,
    commands_select,
    commands_list,
    commands_process,
    commands_migrate,
    commands_analyze,
)

app = typer.Typer(
    name="ocean",
    help="Ocean SDK - Query and manage ML benchmark data",
    add_completion=False,
    no_args_is_help=True,
)

# Register command groups
app.add_typer(commands_db.app, name="db")
app.add_typer(commands_select.app, name="select")
app.add_typer(commands_list.app, name="list")
app.add_typer(commands_process.app, name="process")
app.add_typer(commands_migrate.app, name="migrate")
app.add_typer(commands_analyze.app, name="analyze")

def main():
    """Main entry point."""
    try:
        app()
    except KeyboardInterrupt:
        typer.echo("\n\nInterrupted", err=True)
        sys.exit(130)
    except Exception as e:
        typer.echo(f"Error: {e}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
