"""Session management commands."""

import time
from typing import Optional

import httpx
import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from typing_extensions import Annotated

from tools.orchestrator_replay.constants import GCS_BUCKET
from tools.orchestrator_replay.session import (
    cleanup_sandbox,
    get_sandbox_status,
    init_sandbox,
)

# Initialize Rich console
console = Console()

# Create session subcommand app
session_app = typer.Typer(
    help="Manage replay sessions (start, stop, reset, status)",
    no_args_is_help=True,
)


@session_app.command("start")
def session_start(
    task_id: Annotated[str, typer.Argument(help="Task ID for the session")],
    run_id: Annotated[
        Optional[str],
        typer.Option(help="Custom run ID (auto-generated if not provided)"),
    ] = None,
    timeout: Annotated[int, typer.Option(help="HTTP timeout in seconds")] = 300,
):
    """
    Start a new replay session without running any notebook.

    This initializes a sandbox environment that you can later use for replay.
    The session will remain active until you explicitly stop it.

    A session is uniquely identified by task_id + run_id (session_id = {task_id}_{run_id})

    Example:
        orch-replay session start my_task_id
        orch-replay session start my_task_id --run-id my_custom_run
    """
    if run_id is None:
        run_id = f"session_{task_id}_{int(time.time())}"

    session_id = run_id

    console.print(
        Panel(
            f"[bold blue]Starting Session[/bold blue]\n\n"
            f"[cyan]Task ID:[/cyan] {task_id}\n"
            f"[cyan]Run ID:[/cyan] {run_id}\n"
            f"[cyan]Session ID:[/cyan] {session_id}",
            title="Session Initialization",
            border_style="blue",
        )
    )

    try:
        with httpx.Client(timeout=timeout) as client:
            result = init_sandbox(client, run_id, task_id)

            if not result["success"]:
                console.print(f"[red]Failed to start session: {result['error']}[/red]")
                raise typer.Exit(code=1)

            console.print("\n[green]Session started successfully![/green]")

            # Create a table for session details
            table = Table(title="Session Details", show_header=False, box=None)
            table.add_column("Key", style="cyan")
            table.add_column("Value", style="white")
            table.add_row("Task ID", task_id)
            table.add_row("Run ID", run_id)
            table.add_row("Session ID", session_id)
            console.print(table)

            console.print("\n[bold]Available commands:[/bold]")
            console.print(
                f"  [dim]Stop session:[/dim] orch-replay session stop {task_id} {run_id}"
            )
            console.print(
                f"  [dim]Check status:[/dim] orch-replay session status {task_id} {run_id}"
            )

    except Exception as e:
        console.print(f"[red]Error starting session: {e}[/red]")
        raise typer.Exit(code=1)


@session_app.command("stop")
def session_stop(
    task_id: Annotated[str, typer.Argument(help="Task ID for the session")],
    run_id: Annotated[str, typer.Argument(help="Run ID for the session")],
    timeout: Annotated[int, typer.Option(help="HTTP timeout in seconds")] = 300,
):
    """
    Stop an active replay session and cleanup resources.

    This terminates the sandbox environment and frees up resources.

    Example:
        orch-replay session stop my_task_id my_run_id
    """
    session_id = run_id

    console.print(
        Panel(
            f"[bold red]Stopping Session[/bold red]\n\n"
            f"[cyan]Task ID:[/cyan] {task_id}\n"
            f"[cyan]Run ID:[/cyan] {run_id}\n"
            f"[cyan]Session ID:[/cyan] {session_id}",
            title="Session Cleanup",
            border_style="red",
        )
    )

    try:
        with httpx.Client(timeout=timeout) as client:
            output_file = cleanup_sandbox(client, run_id, task_id)

            if output_file:
                # NOTE: this is a hack due to things on the
                output_file = output_file.replace("/data/", f"gcs://{GCS_BUCKET}")
                console.print(f"\n[green]Output file stored at:[/green] {output_file}")
            else:
                console.print("\n[green]Session stopped successfully[/green]")

    except Exception as e:
        console.print(f"[red]Error stopping session: {e}[/red]")
        raise typer.Exit(code=1)


@session_app.command("reset")
def session_reset(
    task_id: Annotated[str, typer.Argument(help="Task ID for the session")],
    run_id: Annotated[str, typer.Argument(help="Run ID for the session")],
    timeout: Annotated[int, typer.Option(help="HTTP timeout in seconds")] = 300,
):
    """
    Reset a session to its initial state (clear executed cells).

    This resets the notebook state without tearing down the sandbox,
    allowing you to replay from the beginning without the cold start time.

    Example:
        orch-replay session reset my_task_id my_run_id
    """
    session_id = run_id

    console.print(
        Panel(
            f"[bold yellow]Resetting Session[/bold yellow]\n\n"
            f"[cyan]Task ID:[/cyan] {task_id}\n"
            f"[cyan]Run ID:[/cyan] {run_id}\n"
            f"[cyan]Session ID:[/cyan] {session_id}",
            title="Session Reset",
            border_style="yellow",
        )
    )

    # TODO: Implement session reset
    # This requires adding a reset endpoint to the Modal service that:
    # 1. Clears the kernel manager's cell execution history
    # 2. Resets the notebook state without destroying the sandbox
    # 3. Returns success/failure status
    #
    # Expected endpoint: POST /reset-session
    # Payload: {"instance_id": task_id, "run_id": run_id, "notebook_id": "main"}
    #
    # Implementation would be similar to:
    # with httpx.Client(timeout=timeout) as client:
    #     response = client.post(
    #         f"{BASE_URL}-reset-session.modal.run",
    #         json={"instance_id": task_id, "run_id": run_id, "notebook_id": "main"}
    #     )
    #     # Handle response...

    console.print("\n[yellow]Session reset not yet implemented[/yellow]")
    console.print("This feature requires adding a reset endpoint to the Modal service.")
    raise typer.Exit(code=1)


@session_app.command("status")
def session_status(
    task_id: Annotated[str, typer.Argument(help="Task ID for the session")],
    run_id: Annotated[str, typer.Argument(help="Run ID for the session")],
    timeout: Annotated[int, typer.Option(help="HTTP timeout in seconds")] = 300,
):
    """
    Check the status of a replay session.

    This queries the sandbox to see if it exists and how many cells have been executed.

    Example:
        orch-replay session status my_task_id my_run_id
    """
    session_id = run_id

    console.print(
        Panel(
            f"[bold blue]Checking Session Status[/bold blue]\n\n"
            f"[cyan]Task ID:[/cyan] {task_id}\n"
            f"[cyan]Run ID:[/cyan] {run_id}\n"
            f"[cyan]Session ID:[/cyan] {session_id}",
            title="Status Check",
            border_style="blue",
        )
    )
    console.print()

    try:
        with httpx.Client(timeout=timeout) as client:
            status = get_sandbox_status(client, run_id, task_id)

            if "error" in status:
                console.print(f"[red]Error: {status['error']}[/red]")
                raise typer.Exit(code=1)

            if not status.get("exists", False):
                console.print("[red]Session does not exist[/red]")
                console.print("\n[bold]To start a new session, run:[/bold]")
                console.print(
                    f"  [dim]orch-replay session start {task_id} --run-id {run_id}[/dim]"
                )
                raise typer.Exit(code=1)

            console.print("[green]Session exists[/green]")

            # Create a table for status details
            table = Table(title="Session Status", show_header=False, box=None)
            table.add_column("Property", style="cyan")
            table.add_column("Value", style="white")
            table.add_row("Exists", str(status.get("exists", False)))
            table.add_row("Is Setup", str(status.get("is_setup", False)))
            table.add_row("Cells Executed", str(status.get("cells_executed", 0)))
            table.add_row("Notebook ID", str(status.get("notebook_id", "unknown")))
            console.print(table)

    except Exception as e:
        console.print(f"[red]Error checking session status: {e}[/red]")
        raise typer.Exit(code=1)
