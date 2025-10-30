"""Migration commands for data import."""

from datetime import datetime
from pathlib import Path
from typing import List, Optional

import typer  # type: ignore
from typing_extensions import Annotated

from fundamental_ocean.cli.types import ConfigOption, ProfileOption
from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.migration.migration_interface import LangSmithProject

app = typer.Typer(help="Backfill traces from LangSmith", no_args_is_help=True)


@app.callback(invoke_without_command=True, no_args_is_help=True)
def migrate(
    ctx: typer.Context,
    benchmark_run: Annotated[
        Optional[List[str]],
        typer.Option(
            "--benchmark-run",
            "-r",
            help="Benchmark run ID(s) to backfill traces for",
        ),
    ] = None,
    benchmark_run_file: Annotated[
        Optional[Path],
        typer.Option(
            "--benchmark-run-file",
            "-f",
            help="File containing benchmark run IDs (one per line)",
        ),
    ] = None,
    start_time: Annotated[
        Optional[datetime],
        typer.Option("--start-time", help="Start time for trace export (ISO format)"),
    ] = None,
    end_time: Annotated[
        Optional[datetime],
        typer.Option("--end-time", help="End time for trace export (ISO format)"),
    ] = None,
    buffer_minutes: Annotated[
        int,
        typer.Option(
            "--buffer-minutes",
            help="Minutes to add before earliest execution start time",
        ),
    ] = 30,
    project: Annotated[
        Optional[LangSmithProject],
        typer.Option(
            "--project",
            help="LangSmith project: 'longcut-benchmark' or 'longcut-staging' (auto-inferred if not provided)",
        ),
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Preview without making changes")
    ] = False,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """
    Backfill LangSmith traces and link to executions (non-blocking).

    This command creates an export job and returns immediately.
    Processing happens asynchronously when the export completes
    (via the export poller that runs every 10 minutes).

    Provide EITHER benchmark run IDs OR explicit start/end times (not both).

    Examples:
        # By benchmark run ID
        ocean migrate -r benchmark_20251027_030706_c0f7b78d

        # Multiple runs
        ocean migrate -r benchmark_20251027_... -r benchmark_20251028_...

        # From file
        ocean migrate -f benchmark_runs.txt

        # By explicit timeframe
        ocean migrate --start-time "2024-10-27T00:00:00" --end-time "2024-10-28T00:00:00"
    """
    try:
        with Ocean() as ocean:
            result = ocean.migrate.backfill(
                benchmark_runs=list(benchmark_run) if benchmark_run else None,
                benchmark_run_file=benchmark_run_file,
                start_time=start_time,
                end_time=end_time,
                buffer_minutes=buffer_minutes,
                project=project,
                dry_run=dry_run,
            )

        # Display export details (backfill already prints most info)
        typer.echo("")
        typer.echo(f"📦 Job ID: {result['export_id']}")
        typer.echo(f"📊 Status: {result['status']}")

        typer.echo("\n⏳ Modal job will create the export and return immediately.")
        typer.echo("   Processing will start automatically when export completes.")
        typer.echo("   Polling happens every 10 minutes.")

        typer.echo("\n🔗 Monitor progress:")
        typer.echo(f"   {result['monitor_url']}")

    except ValueError as e:
        typer.echo(f"❌ {e}", err=True)
        raise typer.Exit(1)
    except FileNotFoundError as e:
        typer.echo(f"❌ {e}", err=True)
        raise typer.Exit(1)
    except Exception as e:
        typer.echo(f"❌ Failed to create export: {e}", err=True)
        raise typer.Exit(1)
