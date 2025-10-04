"""Migration commands for data import."""

from typing import Optional
import typer
from typing_extensions import Annotated

from fundamental_ocean.cli.types import ProfileOption, ConfigOption
import fundamental_ocean.utils.modal_utils as modal_utils

app = typer.Typer(help="Run data migration jobs on Modal", no_args_is_help=True)

MODAL_DASHBOARD_URL = "https://modal.com/apps/fundamental-ocean-cron"


def _print_job_launched(job_name: str, call):
    """Print standardized job launch message."""
    typer.echo(f"✅ {job_name} job launched!")
    typer.echo(f"   Function ID: {call.object_id}")
    typer.echo(f"   Monitor progress at: {MODAL_DASHBOARD_URL}")


@app.command("langsmith")
def langsmith(
    hours: Annotated[int, typer.Option("--hours", help="Hours of data to process")] = 5,
    project: Annotated[
        str, typer.Option("--project", help="LangSmith project name")
    ] = "longcut-benchmark",
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Preview without changes")
    ] = False,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Trigger LangSmith to CloudSQL migration."""
    typer.echo("🚀 Launching LangSmith migration job...")
    typer.echo(f"   Project: {project}")
    typer.echo(f"   Hours: {hours}")
    typer.echo(f"   Dry run: {dry_run}")

    try:
        migrate_fn = modal_utils.get_modal_function(
            "fundamental-ocean-cron", "migrate_langsmith"
        )
        call = migrate_fn.spawn(hours=hours, project=project, dry_run=dry_run)
        _print_job_launched("LangSmith migration", call)
    except Exception as e:
        typer.echo(f"❌ Failed to launch job: {e}", err=True)
        raise typer.Exit(1)


@app.command("longcut")
def longcut(
    hours: Annotated[int, typer.Option("--hours", help="Hours of data to process")] = 5,
    bucket: Annotated[
        Optional[str], typer.Option("--bucket", help="GCS bucket name")
    ] = None,
    max_workers: Annotated[
        int, typer.Option("--max-workers", help="Max parallel workers")
    ] = 30,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Preview without changes")
    ] = False,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Trigger Longcut GCS to CloudSQL migration."""
    typer.echo("🚀 Launching Longcut migration job...")
    typer.echo(f"   Hours: {hours}")
    typer.echo(f"   Bucket: {bucket or 'default'}")
    typer.echo(f"   Max workers: {max_workers}")
    typer.echo(f"   Dry run: {dry_run}")

    try:
        migrate_fn = modal_utils.get_modal_function(
            "fundamental-ocean-cron", "migrate_longcut"
        )
        call = migrate_fn.spawn(
            hours=hours,
            bucket=bucket,
            max_workers=max_workers,
            dry_run=dry_run,
        )
        _print_job_launched("Longcut migration", call)
    except Exception as e:
        typer.echo(f"❌ Failed to launch job: {e}", err=True)
        raise typer.Exit(1)


@app.command("shortcut")
def shortcut(
    hours: Annotated[int, typer.Option("--hours", help="Hours of data to process")] = 5,
    bucket: Annotated[
        Optional[str], typer.Option("--bucket", help="GCS bucket name")
    ] = None,
    max_workers: Annotated[
        int, typer.Option("--max-workers", help="Max parallel workers")
    ] = 30,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Preview without changes")
    ] = False,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Trigger Shortcut GCS to CloudSQL migration."""
    typer.echo("🚀 Launching Shortcut migration job...")
    typer.echo(f"   Hours: {hours}")
    typer.echo(f"   Bucket: {bucket or 'default'}")
    typer.echo(f"   Max workers: {max_workers}")
    typer.echo(f"   Dry run: {dry_run}")

    try:
        migrate_fn = modal_utils.get_modal_function(
            "fundamental-ocean-cron", "migrate_shortcut"
        )
        call = migrate_fn.spawn(
            hours=hours,
            bucket=bucket,
            max_workers=max_workers,
            dry_run=dry_run,
        )
        _print_job_launched("Shortcut migration", call)
    except Exception as e:
        typer.echo(f"❌ Failed to launch job: {e}", err=True)
        raise typer.Exit(1)


@app.command("programmatic")
def programmatic(
    hours: Annotated[int, typer.Option("--hours", help="Hours of data to process")] = 5,
    max_workers: Annotated[
        int, typer.Option("--max-workers", help="Max parallel workers")
    ] = 30,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Preview without changes")
    ] = False,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Trigger programmatic verification migration."""
    typer.echo("🚀 Launching programmatic verification migration job...")
    typer.echo(f"   Hours: {hours}")
    typer.echo(f"   Max workers: {max_workers}")
    typer.echo(f"   Dry run: {dry_run}")

    try:
        migrate_fn = modal_utils.get_modal_function(
            "fundamental-ocean-cron", "migrate_programmatic_verifications"
        )
        call = migrate_fn.spawn(
            hours=hours,
            max_workers=max_workers,
            dry_run=dry_run,
        )
        _print_job_launched("Programmatic verification migration", call)
    except Exception as e:
        typer.echo(f"❌ Failed to launch job: {e}", err=True)
        raise typer.Exit(1)
