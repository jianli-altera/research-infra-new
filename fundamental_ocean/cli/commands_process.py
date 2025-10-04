"""Process commands for managing Modal jobs."""

from typing import Optional, List
import typer
from typing_extensions import Annotated
from rich.console import Console
from rich.table import Table
from rich import box

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.cli.types import ProfileOption, ConfigOption

app = typer.Typer(help="Process data on Modal", no_args_is_help=True)
console = Console()


@app.command("submit")
def submit(
    manifest: Annotated[str, typer.Option("--manifest", help="Manifest path")],
    script: Annotated[str, typer.Option("--script", help="Processing script path")],
    output: Annotated[Optional[str], typer.Option("--out", help="Output path")] = None,
    packages: Annotated[
        Optional[List[str]], typer.Option("--package", help="Pip packages")
    ] = None,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Submit a processing job to Modal."""
    with Ocean(profile=profile, config_path=config) as ocean:
        manifest_obj = Manifest.load(manifest)

        job = ocean.process.submit(
            manifest=manifest_obj,
            script=script,
            output_path=output,
            packages=packages or [],
        )

        typer.echo(f"\n✓ Job submitted: {job['run_id']}")
        typer.echo(f"  Status: {job['status']}")
        typer.echo(f"  Output: {job['output_path']}")
        typer.echo(f"  Modal function ID: {job.get('modal_function_id')}")
        typer.echo(f"\nCheck status: ocean process status {job['run_id']}")
        typer.echo("View logs: ocean process logs")


@app.command("status")
def status(
    run_id: Annotated[str, typer.Argument(help="Job run ID")],
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Get status of a processing job."""
    with Ocean(profile=profile, config_path=config) as ocean:
        job_status = ocean.process.status(run_id)

        if "error" in job_status:
            typer.echo(f"❌ {job_status['error']}", err=True)
            raise typer.Exit(1)

        typer.echo(f"\n📊 Job: {run_id}")
        typer.echo(f"  Status: {job_status['status']}")
        typer.echo(f"  Submitted: {job_status.get('submitted_at')}")
        typer.echo(f"  Output: {job_status.get('output_path')}")

        if job_status.get("error"):
            typer.echo(f"  Error: {job_status['error']}")


@app.command("logs")
def logs(
    run_id: Annotated[
        Optional[str], typer.Argument(help="Job run ID (optional)")
    ] = None,
    follow: Annotated[bool, typer.Option("--follow", "-f", help="Stream logs")] = False,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """View logs for processing jobs."""
    with Ocean(profile=profile, config_path=config) as ocean:
        log_output = ocean.process.logs(run_id, follow=follow)
        typer.echo(log_output)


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
        typer.echo(f"  Ocean path: {job_output['output_path']}")
        typer.echo(f"  GCS URI: {job_output['output_uri']}")
        typer.echo("\n📥 Download:")
        typer.echo(f"  {job_output['download_command']}")
        typer.echo("\n📋 List files:")
        typer.echo(f"  {job_output['list_command']}")
