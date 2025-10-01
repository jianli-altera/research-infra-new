"""Session management commands."""

import time
from typing import Optional

import httpx
import typer
from typing_extensions import Annotated

from ..constants import GCS_BUCKET
from ..session import cleanup_sandbox, get_sandbox_status, get_session_id, init_sandbox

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
                # NOTE: this is a hack due to things on the
                output_file = output_file.replace("/data/", f"gcs://{GCS_BUCKET}")
                typer.echo(f"\n📁 Output file would store at: {output_file}")

    except Exception as e:
        typer.echo(f"❌ Error stopping session: {e}", err=True)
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
    session_id = get_session_id(task_id, run_id)

    typer.echo("🔄 Resetting session...")
    typer.echo(f"   Task ID:    {task_id}")
    typer.echo(f"   Run ID:     {run_id}")
    typer.echo(f"   Session ID: {session_id}")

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

    typer.echo("\n⚠️  Session reset not yet implemented", err=True)
    typer.echo("This feature requires adding a reset endpoint to the Modal service.")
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
