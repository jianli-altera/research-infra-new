"""Notebook replay and verification commands."""

import time
from pathlib import Path
from typing import Optional

import typer
from typing_extensions import Annotated

from ..notebook import replay_notebook, verify_run
from ..session import get_session_id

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
    use_existing_session: Annotated[
        bool,
        typer.Option(
            "--use-existing-session",
            help="Use an existing session (skip init and cleanup)",
        ),
    ] = False,
    no_cleanup: Annotated[
        bool,
        typer.Option(
            "--no-cleanup",
            help="Don't cleanup session after completion (keep it alive)",
        ),
    ] = False,
):
    """
    Replay a notebook from start to finish.

    Session Management:
    - Default: Creates new session, runs notebook, cleans up (one-off replay)
    - --use-existing-session: Uses existing session without init/cleanup
    - --no-cleanup: Creates session but keeps it alive after completion

    Example:
        # One-off replay (default)
        orch-replay run notebook my_task_id ./notebook.ipynb

        # Use existing session (fast iteration)
        orch-replay session start my_task_id --run-id my_run
        orch-replay run notebook my_task_id ./notebook.ipynb --run-id my_run --use-existing-session

        # Start session and keep it alive
        orch-replay run notebook my_task_id ./notebook.ipynb --no-cleanup

        # Verify results after replay
        orch-replay run verify my_task_id my_run_id
    """
    if run_id is None:
        run_id = f"replay_{task_id}_{int(time.time())}"

    if not notebook.exists():
        typer.echo(f"❌ Notebook not found: {notebook}", err=True)
        raise typer.Exit(code=1)

    # Determine session lifecycle flags
    if use_existing_session:
        init_session = False
        cleanup_session = False
    elif no_cleanup:
        init_session = True
        cleanup_session = False
    else:
        # Default: one-off replay
        init_session = True
        cleanup_session = True

    session_id = get_session_id(task_id, run_id)
    typer.echo(f"📓 Replaying notebook: {notebook}")
    typer.echo(f"   Session ID: {session_id}")
    typer.echo(f"   Init session: {init_session}")
    typer.echo(f"   Cleanup after: {cleanup_session}")
    typer.echo()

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
        )

        if result:
            typer.echo("\n🎉 Successfully replayed notebook!")
            typer.echo(f"Run ID: {result}")
            if not cleanup_session:
                typer.echo(f"\n⚠️  Session {session_id} is still active")
                typer.echo("To stop it, run:")
                typer.echo(f"  orch-replay session stop {task_id} {run_id}")
            raise typer.Exit(code=0)
        else:
            typer.echo("\n❌ Notebook replay failed", err=True)
            raise typer.Exit(code=1)

    except KeyboardInterrupt:
        typer.echo("\n🛑 Interrupted by user. Cleanup handled.", err=True)
        raise typer.Exit(code=130)
    except Exception as e:
        typer.echo(f"\n❌ Unexpected error: {e}", err=True)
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
    from ..notebook import GCS_RESULT_PREFIX

    session_id = get_session_id(task_id, run_id)
    output_file = f"{GCS_RESULT_PREFIX}/{task_id}/{run_id}/output.xlsx"

    typer.echo("🔍 Verifying run...")
    typer.echo(f"   Task ID:    {task_id}")
    typer.echo(f"   Run ID:     {run_id}")
    typer.echo(f"   Session ID: {session_id}")
    typer.echo(f"   Output:     {output_file}")
    typer.echo()

    try:
        verify_run(output_file, task_id, wait_result_seconds=wait_seconds)
        typer.echo("\n✅ Verification complete!")

    except Exception as e:
        typer.echo(f"\n❌ Verification failed: {e}", err=True)
        raise typer.Exit(code=1)
