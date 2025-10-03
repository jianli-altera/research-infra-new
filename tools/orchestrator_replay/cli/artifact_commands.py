"""Artifact download commands."""

from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from typing_extensions import Annotated

from tools.orchestrator_replay.artifact import download_notebook, download_run_files

# Initialize Rich console
console = Console()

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
    console.print(
        Panel(
            f"[bold blue]Downloading Artifacts[/bold blue]\n\n"
            f"[cyan]Task ID:[/cyan] {task_id}\n"
            f"[cyan]Run ID:[/cyan] {run_id}\n"
            f"[cyan]Output Directory:[/cyan] {output_dir}",
            title="Download Configuration",
            border_style="blue",
        )
    )
    console.print()

    try:
        local_path = download_notebook(task_id, run_id, str(output_dir))
        console.print(
            f"\n[green]Successfully downloaded notebooks to:[/green] {local_path}"
        )

        local_path = download_run_files(run_id, task_id, str(output_dir))
        console.print(
            f"\n[green]Successfully downloaded run files to:[/green] {local_path}"
        )

        console.print(
            "\n[bold green]All artifacts downloaded successfully![/bold green]"
        )

    except Exception as e:
        console.print(f"\n[red]Error downloading artifacts: {e}[/red]")
        raise typer.Exit(code=1)
