"""Artifact download commands."""

from pathlib import Path

import typer
from typing_extensions import Annotated

from tools.orchestrator_replay.artifact import download_notebook, download_run_files

# Create artifact subcommand app
artifact_app = typer.Typer(
    help="Download artifacts (notebooks, files)",
    no_args_is_help=True,
)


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
