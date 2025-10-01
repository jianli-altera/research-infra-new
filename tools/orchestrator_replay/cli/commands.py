"""CLI commands for orchestrator replay tool.

This module provides the Typer-based CLI interface for session management,
notebook replay, and artifact downloads.
"""

import time
from pathlib import Path
from typing import Optional

import httpx
import typer
from typing_extensions import Annotated

from ..artifact import download_notebook, download_run_files
from ..notebook import replay_notebook, verify_run
from ..session import cleanup_sandbox, get_sandbox_status, get_session_id, init_sandbox

# Create main app and subcommands
app = typer.Typer(
    name="orch-replay",
    help="CLI tool for managing orchestrator replay sessions, running notebooks, and downloading artifacts.",
    no_args_is_help=True,
)

session_app = typer.Typer(
    help="Manage replay sessions (start, stop)",
    no_args_is_help=True,
)
run_app = typer.Typer(
    help="Run notebook replays",
    no_args_is_help=True,
)
artifact_app = typer.Typer(
    help="Download artifacts (notebooks, files)",
    no_args_is_help=True,
)

app.add_typer(session_app, name="session")
app.add_typer(run_app, name="run")
app.add_typer(artifact_app, name="artifact")

# Global state for active sessions (for CLI use)
_active_sessions = {}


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

    session_id = get_session_id(task_id, run_id)

    typer.echo("🚀 Starting session...")
    typer.echo(f"   Task ID:    {task_id}")
    typer.echo(f"   Run ID:     {run_id}")
    typer.echo(f"   Session ID: {session_id}")

    try:
        with httpx.Client(timeout=timeout) as client:
            result = init_sandbox(client, run_id, task_id)

            if not result["success"]:
                typer.echo(f"❌ Failed to start session: {result['error']}", err=True)
                raise typer.Exit(code=1)

            typer.echo("\n✅ Session started successfully!")
            typer.echo("\nSession details:")
            typer.echo(f"  Task ID:    {task_id}")
            typer.echo(f"  Run ID:     {run_id}")
            typer.echo(f"  Session ID: {session_id}")
            typer.echo("\nTo stop this session, run:")
            typer.echo(f"  orch-replay session stop {task_id} {run_id}")
            typer.echo("\nTo check session status, run:")
            typer.echo(f"  orch-replay session status {task_id} {run_id}")

            # Store session info (in-memory, only persists during CLI lifetime)
            _active_sessions[session_id] = {"task_id": task_id, "run_id": run_id}

    except Exception as e:
        typer.echo(f"❌ Error starting session: {e}", err=True)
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
    session_id = get_session_id(task_id, run_id)

    typer.echo("🛑 Stopping session...")
    typer.echo(f"   Task ID:    {task_id}")
    typer.echo(f"   Run ID:     {run_id}")
    typer.echo(f"   Session ID: {session_id}")

    try:
        with httpx.Client(timeout=timeout) as client:
            output_file = cleanup_sandbox(client, run_id, task_id)

            if output_file:
                typer.echo(f"\n📁 Output file: {output_file}")

            # Remove from active sessions
            if session_id in _active_sessions:
                del _active_sessions[session_id]

    except Exception as e:
        typer.echo(f"❌ Error stopping session: {e}", err=True)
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
    session_id = get_session_id(task_id, run_id)

    typer.echo("🔍 Checking session status...")
    typer.echo(f"   Task ID:    {task_id}")
    typer.echo(f"   Run ID:     {run_id}")
    typer.echo(f"   Session ID: {session_id}")
    typer.echo()

    try:
        with httpx.Client(timeout=timeout) as client:
            status = get_sandbox_status(client, run_id, task_id)

            if "error" in status:
                typer.echo(f"❌ Error: {status['error']}", err=True)
                raise typer.Exit(code=1)

            if not status.get("exists", False):
                typer.echo("❌ Session does not exist")
                typer.echo("\nTo start a new session, run:")
                typer.echo(f"  orch-replay session start {task_id} --run-id {run_id}")
                raise typer.Exit(code=1)

            typer.echo("✅ Session exists")
            typer.echo("\nStatus:")
            typer.echo(f"  Exists:         {status.get('exists', False)}")
            typer.echo(f"  Is Setup:       {status.get('is_setup', False)}")
            typer.echo(f"  Cells Executed: {status.get('cells_executed', 0)}")
            typer.echo(f"  Notebook ID:    {status.get('notebook_id', 'unknown')}")

    except Exception as e:
        typer.echo(f"❌ Error checking session status: {e}", err=True)
        raise typer.Exit(code=1)


@run_app.command("notebook")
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


@artifact_app.command("download")
def artifact_download(
    task_id: Annotated[str, typer.Argument(help="Task ID to download")],
    run_id: Annotated[str, typer.Argument(help="Run ID to download")],
    output_dir: Annotated[
        Path, typer.Option(help="Output directory for downloads")
    ] = Path("./downloads"),
):
    """
    Download notebook artifacts from Modal volume to local directory.

    This will download all notebook files associated with the given task and run.

    Example:
        orch-replay artifact download my_task_id my_run_id
        orch-replay artifact download my_task_id my_run_id --output-dir ./my_downloads
    """
    typer.echo("📥 Downloading artifacts...")
    typer.echo(f"   Task ID: {task_id}")
    typer.echo(f"   Run ID:  {run_id}")
    typer.echo(f"   Output:  {output_dir}")
    typer.echo()

    try:
        local_path = download_notebook(task_id, run_id, str(output_dir))
        typer.echo(f"\n✅ Successfully downloaded notebooks to: {local_path}")

        local_path = download_run_files(run_id, task_id, str(output_dir))
        typer.echo(f"\n🎉 Successfully downloaded run files to: {local_path}")

    except Exception as e:
        typer.echo(f"\n❌ Error downloading artifacts: {e}", err=True)
        raise typer.Exit(code=1)


def main():
    """Entry point for the CLI."""
    app()


if __name__ == "__main__":
    main()
