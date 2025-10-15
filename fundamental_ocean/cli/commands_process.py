"""Process commands for managing Modal jobs."""

import traceback
from typing import List, Optional

import typer  # type: ignore
from rich import box  # type: ignore
from rich.console import Console  # type: ignore
from rich.table import Table  # type: ignore
from typing_extensions import Annotated

from fundamental_ocean.cli.types import ConfigOption, ProfileOption
from fundamental_ocean.core.ocean import Ocean

app = typer.Typer(help="Process data on Modal", no_args_is_help=True)
console = Console()


@app.command("submit")
def submit(
    manifest: Annotated[str, typer.Option("--manifest", help="Manifest path")],
    script: Annotated[str, typer.Option("--script", help="Processing script path")],
    packages: Annotated[
        Optional[List[str]], typer.Option("--package", help="Pip packages")
    ] = None,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Submit a processing job to Modal."""
    with Ocean(profile=profile, config_path=config) as ocean:
        job = ocean.process.submit(
            manifest=manifest,
            script=script,
            packages=packages or [],
        )

        typer.echo(f"\n✓ Job submitted: {job['run_id']}")
        typer.echo(f"  Status: {job['status']}")
        typer.echo(f"  Modal function ID: {job.get('modal_function_id')}")
        typer.echo(f"View logs: modal app logs {job['modal_app_id']}")
        typer.echo(
            f"Retrieve processed data: ocean process retrieve {job['run_id']} --list"
        )


@app.command("logs")
def logs(
    modal_app_id: Annotated[str, typer.Argument(help="Modal app ID")],
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """View logs for processing jobs by streaming from Modal.

    Examples:
        ocean process logs ap-123abc
        ocean process logs ap-123abc --follow
    """
    import subprocess
    import sys

    try:
        # Build the modal command
        cmd = ["modal", "app", "logs", modal_app_id]

        typer.echo(f"📋 Fetching logs for Modal app: {modal_app_id}")
        typer.echo(f"Running: {' '.join(cmd)}\n")

        # Run the modal CLI command and stream output
        result = subprocess.run(cmd, check=True)

        sys.exit(result.returncode)

    except subprocess.CalledProcessError as e:
        typer.echo(f"❌ Failed to fetch logs: {e}", err=True)
        typer.echo("\n💡 Tips:", err=True)
        typer.echo("  - Check if the Modal app ID is correct", err=True)
        typer.echo("  - Run 'modal app list' to see all apps", err=True)
        typer.echo("  - Ephemeral apps may have already terminated", err=True)
        raise typer.Exit(code=1)
    except FileNotFoundError:
        typer.echo("❌ Modal CLI not found", err=True)
        typer.echo("Install it with: pip install modal", err=True)
        raise typer.Exit(code=1)


@app.command("list")
def list_jobs(
    limit: Annotated[int, typer.Option("--limit", "-n")] = 20,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """List recent processing jobs."""
    with Ocean(profile=profile, config_path=config) as ocean:
        jobs = ocean.process.list(limit=limit)

        if not jobs:
            typer.echo("No processing jobs found")
            return

        table = Table(
            title="🔄 Processing Jobs",
            show_header=True,
            header_style="bold cyan",
            box=box.SIMPLE,
        )

        table.add_column("Run ID", style="yellow", overflow="ellipsis")
        table.add_column("Status", style="magenta")
        table.add_column("Dataset Size", justify="right", style="blue")
        table.add_column("Submitted", style="dim")

        for job in jobs:
            table.add_row(
                job.get("run_id", "unknown"),
                job.get("status", "unknown"),
                str(job.get("dataset_size", 0)),
                job.get("submitted_at", "unknown"),
            )

        console.print(table)
        console.print(f"\n[bold]Total:[/bold] {len(jobs)} jobs")


@app.command("output")
def output(
    run_id: Annotated[str, typer.Argument(help="Job run ID")],
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Get output location for a processing job."""
    with Ocean(profile=profile, config_path=config) as ocean:
        job_output = ocean.process.output(run_id)

        if "error" in job_output:
            typer.echo(f"❌ {job_output['error']}", err=True)
            raise typer.Exit(1)

        typer.echo(f"\n📁 Output for job: {run_id}")
        typer.echo(f"  Status: {job_output['status']}")
        typer.echo(f"  GCS URI: {job_output['output_uri']}")
        typer.echo("\n📥 Download:")
        typer.echo(f"  {job_output['download_command']}")
        typer.echo("\n📋 List files:")
        typer.echo(f"  {job_output['list_command']}")


@app.command("retrieve")
def retrieve(
    run_id: Annotated[str, typer.Argument(help="Job run ID")],
    list_only: Annotated[
        bool, typer.Option("--list", "-l", help="List files only, don't download")
    ] = False,
    output_dir: Annotated[
        Optional[str], typer.Option("--output", "-o", help="Local output directory")
    ] = None,
    dataset: Annotated[
        Optional[str], typer.Option("--dataset", "-d", help="Dataset name")
    ] = None,
    split: Annotated[
        str, typer.Option("--split", "-s", help="Dataset split")
    ] = "train",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Retrieve (download) or list processing job output.

    The output URI is inferred from the run_id using the convention:
    ocean://staging/{dataset}/{split}/processed/{run_id}/

    Examples:
        ocean process retrieve proc_20251003_123456 --dataset my_data --split test --list          # List files
        ocean process retrieve proc_20251003_123456 --dataset my_data --split test                 # Download to ./proc_20251003_123456/
        ocean process retrieve proc_20251003_123456 --dataset my_data --split test --output ./my-results/  # Download to specific dir
    """
    if not dataset:
        typer.echo(
            "❌ Error: --dataset is required when using a process run ID", err=True
        )
        raise typer.Exit(1)

    with Ocean(profile=profile, config_path=config) as ocean:
        try:
            ocean.process.retrieve(
                run_id=run_id,
                list_only=list_only,
                output_dir=output_dir,
                dataset=dataset,
                split=split,
            )
        except Exception:
            typer.echo(f"❌ Error: {traceback.format_exc()}", err=True)
            raise typer.Exit(1)
