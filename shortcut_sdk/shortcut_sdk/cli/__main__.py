"""Main CLI entry point with subcommands."""

import typer

from shortcut_sdk.cli import load_test, run_agent, test_task

app = typer.Typer(
    name="shortcut",
    help="Shortcut SDK CLI - Tools for Excel API testing and automation",
    no_args_is_help=True,
)

# Register subcommands directly (without the "main" wrapper)
app.command(name="load-test", help="Run concurrent query verification load tests")(
    load_test.main
)
app.command(name="test-task", help="Test a single task by name")(test_task.main)
app.command(name="run-agent", help="Upload local file, run query with agent, download result")(
    run_agent.main
)


def main() -> None:
    """Main entry point for the CLI."""
    app()


if __name__ == "__main__":
    main()
