"""Migration commands for data import."""

from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

import typer  # type: ignore
from typing_extensions import Annotated

from fundamental_ocean.cli.types import ConfigOption, ProfileOption
from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.migration.migration_interface import LangSmithProject


def parse_datetime_with_timezone(dt_str: str) -> datetime:
    """Parse datetime string with optional timezone, defaulting to UTC.

    Supports formats:
    - ISO 8601 with timezone: "2025-10-30T00:00:00+00:00" or "2025-10-30T00:00:00Z"
    - ISO 8601 without timezone: "2025-10-30T00:00:00" (assumes UTC)
    - Date only: "2025-10-30" (assumes UTC, time 00:00:00)
    """
    # Try parsing with timezone first
    for fmt in [
        "%Y-%m-%dT%H:%M:%S%z",  # e.g., 2025-10-30T00:00:00+00:00
        "%Y-%m-%d %H:%M:%S%z",  # e.g., 2025-10-30 00:00:00+00:00
    ]:
        try:
            return datetime.strptime(dt_str, fmt)
        except ValueError:
            continue

    # Handle 'Z' suffix (UTC)
    if dt_str.endswith("Z"):
        dt_str = dt_str[:-1]
        dt = datetime.fromisoformat(dt_str)
        return dt.replace(tzinfo=timezone.utc)

    # Try parsing without timezone, then add UTC
    for fmt in [
        "%Y-%m-%dT%H:%M:%S",  # e.g., 2025-10-30T00:00:00
        "%Y-%m-%d %H:%M:%S",  # e.g., 2025-10-30 00:00:00
        "%Y-%m-%d",  # e.g., 2025-10-30
    ]:
        try:
            dt = datetime.strptime(dt_str, fmt)
            # Make timezone-aware with UTC
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    # If all else fails, try fromisoformat
    try:
        dt = datetime.fromisoformat(dt_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        pass

    raise ValueError(
        f"Unable to parse datetime: {dt_str}. "
        f"Supported formats: YYYY-MM-DD, YYYY-MM-DDTHH:MM:SS, YYYY-MM-DDTHH:MM:SS+00:00, YYYY-MM-DDTHH:MM:SSZ"
    )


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
        Optional[str],
        typer.Option(
            "--start-time",
            help="Start time for trace export (ISO format, assumes UTC if no timezone specified)",
        ),
    ] = None,
    end_time: Annotated[
        Optional[str],
        typer.Option(
            "--end-time",
            help="End time for trace export (ISO format, assumes UTC if no timezone specified)",
        ),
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

        # By explicit timeframe (assumes UTC if no timezone specified)
        ocean migrate --start-time "2024-10-27T00:00:00" --end-time "2024-10-28T00:00:00"

        # With explicit timezone
        ocean migrate --start-time "2024-10-27T00:00:00Z" --end-time "2024-10-28T00:00:00Z"
    """
    try:
        # Parse datetime strings if provided
        parsed_start_time = (
            parse_datetime_with_timezone(start_time) if start_time else None
        )
        parsed_end_time = parse_datetime_with_timezone(end_time) if end_time else None

        with Ocean() as ocean:
            result = ocean.migrate.backfill(
                benchmark_runs=list(benchmark_run) if benchmark_run else None,
                benchmark_run_file=benchmark_run_file,
                start_time=parsed_start_time,
                end_time=parsed_end_time,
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
