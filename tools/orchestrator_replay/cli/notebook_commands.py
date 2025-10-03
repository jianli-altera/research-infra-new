"""Notebook replay and verification commands."""

import time
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from typing_extensions import Annotated

from tools.orchestrator_replay.notebook import replay_notebook, verify_run

# Initialize Rich console
console = Console()

# Create run subcommand app
run_app = typer.Typer(
    help="Run notebook replays and verify results",
    no_args_is_help=True,
)


@run_app.command("replay")
def run_notebook(
    task_id: Annotated[str, typer.Argument(help="Task ID")],
    notebook: Annotated[Path, typer.Argument(help="Path to the .ipynb file")],
    run_id: Annotated[
        Optional[str],
        typer.Option(help="Custom run ID (auto-generated if not provided)"),
    ] = None,
    start: Annotated[int, typer.Option(help="Starting cell index (0-based)")] = 0,
    end: Annotated[
        Optional[int], typer.Option(help="Ending cell index (inclusive)")
    ] = None,
    include_markdown: Annotated[
        bool, typer.Option(help="Include markdown cells in execution")
    ] = False,
    timeout: Annotated[int, typer.Option(help="HTTP timeout in seconds")] = 300,
    no_cleanup: Annotated[
        bool,
        typer.Option(
            "--no-cleanup",
            help="Don't cleanup session after completion (keep it alive)",
        ),
    ] = False,
    stop_on_end: Annotated[
        bool,
        typer.Option(
            "--stop-on-end",
            help="Stop replay early if logs contain 'should_continue: end'",
        ),
    ] = False,
):
    """
    Replay a notebook from start to finish.

    Session Management:
    - Default: Creates new session, runs notebook, cleans up (one-off replay)
    - --no-cleanup: Creates session but keeps it alive after completion

    Example:
        # One-off replay (default)
        orch-replay run notebook my_task_id ./notebook.ipynb

        # Use existing session (fast iteration)
        orch-replay session start my_task_id --run-id my_run
        orch-replay run notebook my_task_id ./notebook.ipynb --run-id my_run

        # Start session and keep it alive
        orch-replay run notebook my_task_id ./notebook.ipynb --no-cleanup

        # Verify results after replay
        orch-replay run verify my_task_id my_run_id
    """
    if not notebook.exists():
        console.print(f"[red]Error: Notebook not found: {notebook}[/red]")
        raise typer.Exit(code=1)

    # Determine session lifecycle flags
    if run_id is not None:
        init_session = False
        cleanup_session = False
    elif no_cleanup:
        init_session = True
        cleanup_session = False
    else:
        # Default: one-off replay
        init_session = True
        cleanup_session = True

    if run_id is None:
        run_id = f"replay_{task_id}_{int(time.time())}"

    session_id = run_id

    console.print(
        Panel(
            f"[bold blue]Notebook Replay Configuration[/bold blue]\n\n"
            f"[cyan]Notebook:[/cyan] {notebook}\n"
            f"[cyan]Session ID:[/cyan] {session_id}\n"
            f"[cyan]Init session:[/cyan] {init_session}\n"
            f"[cyan]Cleanup after:[/cyan] {cleanup_session}",
            title="Replay Setup",
            border_style="blue",
        )
    )
    console.print()

    try:
        result = replay_notebook(
            task_id=task_id,
            run_id=run_id,
            notebook_path=notebook,
            start_cell=start,
            end_cell=end,
            skip_markdown=not include_markdown,
            timeout=timeout,
            init_session=init_session,
            cleanup_session=cleanup_session,
            stop_on_end=stop_on_end,
        )

        if result:
            console.print("\n[green]Successfully replayed notebook![/green]")
            console.print(f"[cyan]Run ID:[/cyan] {result}")
            if not cleanup_session:
                console.print(
                    f"\n[yellow]Warning: Session {session_id} is still active[/yellow]"
                )
                console.print("To stop it, run:")
                console.print(
                    f"  [dim]orch-replay session stop {task_id} {run_id}[/dim]"
                )
            return result
        else:
            console.print("\n[red]Notebook replay failed[/red]")
            raise typer.Exit(code=1)

    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user. Cleanup handled.[/yellow]")
        raise typer.Exit(code=130)
    except Exception as e:
        console.print(f"\n[red]Unexpected error: {e}[/red]")
        raise typer.Exit(code=1)


@run_app.command("verify")
def run_verify(
    task_id: Annotated[str, typer.Argument(help="Task ID")],
    run_id: Annotated[str, typer.Argument(help="Run ID")],
    wait_seconds: Annotated[
        int, typer.Option(help="Max seconds to wait for verification")
    ] = 100,
):
    """
    Verify a completed notebook run against golden output.

    This sends the output file to the verification API and waits for results.
    The run must have been completed and the output file must be in GCS.

    Example:
        # After running a notebook
        orch-replay run notebook my_task ./nb.ipynb --run-id my_run

        # Verify the results
        orch-replay run verify my_task my_run

        # With longer wait time
        orch-replay run verify my_task my_run --wait-seconds 200
    """
    from ..constants import GCS_RESULT_PREFIX

    session_id = run_id
    output_file = f"{GCS_RESULT_PREFIX}/{task_id}/{run_id}/output.xlsx"

    console.print(
        Panel(
            f"[bold blue]Verification Configuration[/bold blue]\n\n"
            f"[cyan]Task ID:[/cyan] {task_id}\n"
            f"[cyan]Run ID:[/cyan] {run_id}\n"
            f"[cyan]Session ID:[/cyan] {session_id}\n"
            f"[cyan]Output:[/cyan] {output_file}",
            title="Verification Setup",
            border_style="blue",
        )
    )
    console.print()

    try:
        verify_run(output_file, task_id, wait_result_seconds=wait_seconds)
        console.print("\n[green]Verification complete![/green]")

    except Exception as e:
        console.print(f"\n[red]Verification failed: {e}[/red]")
        raise typer.Exit(code=1)
