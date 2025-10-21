"""Benchmark run commands for starting, monitoring, and managing benchmark runs."""

import json
import time
from typing import List, Optional

import typer  # type: ignore
from rich import box  # type: ignore
from rich.console import Console  # type: ignore
from rich.progress import (  # type: ignore
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
)
from rich.table import Table  # type: ignore
from typing_extensions import Annotated

from fundamental_ocean.cli.types import ConfigOption, ProfileOption
from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.models import (
    BenchmarkRun,
    BenchmarkRunResponse,
    BenchmarkRunStatusType,
)

app = typer.Typer(help="Query and monitor benchmark runs", no_args_is_help=True)
console = Console()


@app.command("status")
def get_benchmark_status(
    benchmark_run_id: Annotated[str, typer.Argument(help="Benchmark run ID")],
    format: Annotated[
        str, typer.Option("--format", help="Output format (table, json, detailed)")
    ] = "table",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Get the status of a benchmark run."""
    with Ocean(profile=profile, config_path=config) as ocean:
        try:
            status = ocean.benchmark_runs.get_status(benchmark_run_id)

            if not status:
                typer.echo(f"❌ Benchmark run not found: {benchmark_run_id}", err=True)
                raise typer.Exit(1)

            if format == "json":
                typer.echo(json.dumps(status.model_dump(), indent=2))
            elif format == "detailed":
                _print_detailed_status(status)
            else:
                _print_table_status(status)

        except Exception as e:
            typer.echo(f"❌ Error: {e}", err=True)
            raise typer.Exit(1)


@app.command("list")
def list_benchmark_runs(
    benchmark_type: Annotated[
        Optional[str], typer.Option("--type", help="Filter by benchmark type")
    ] = None,
    status: Annotated[
        Optional[str],
        typer.Option(
            "--status",
            help="Filter by status (pending, running, completed, failed, cancelled, timeout, partial)",
        ),
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", help="Maximum number of runs to show")
    ] = 20,
    format: Annotated[
        str, typer.Option("--format", help="Output format (table, json)")
    ] = "table",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """List benchmark runs."""
    with Ocean(profile=profile, config_path=config) as ocean:
        try:
            # Validate status if provided
            if status:
                valid_statuses = [s.value for s in BenchmarkRunStatusType]
                if status not in valid_statuses:
                    typer.echo(
                        f"❌ Error: Invalid status '{status}'. Valid statuses: {', '.join(valid_statuses)}",
                        err=True,
                    )
                    raise typer.Exit(1)

            runs = ocean.benchmark_runs.list(
                benchmark_type=benchmark_type, status=status, limit=limit
            )

            if format == "json":
                output = [run.model_dump() for run in runs]
                typer.echo(json.dumps(output, indent=2))
            else:
                _print_runs_table(runs)

        except Exception as e:
            typer.echo(f"❌ Error: {e}", err=True)
            raise typer.Exit(1)


@app.command("monitor")
def monitor_benchmark_run(
    benchmark_run_id: Annotated[
        str, typer.Argument(help="Benchmark run ID to monitor")
    ],
    refresh_interval: Annotated[
        int, typer.Option("--interval", help="Refresh interval in seconds")
    ] = 30,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Monitor a benchmark run with live updates."""
    with Ocean(profile=profile, config_path=config) as ocean:
        try:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TaskProgressColumn(),
                console=console,
            ) as progress:
                task = progress.add_task(f"Monitoring {benchmark_run_id}", total=100)

                while True:
                    status = ocean.benchmark_runs.get_status(benchmark_run_id)

                    if not status:
                        typer.echo(
                            f"❌ Benchmark run not found: {benchmark_run_id}", err=True
                        )
                        break

                    # Calculate completion percentage
                    if status.total_tasks > 0:
                        completion = (status.completed_tasks / status.total_tasks) * 100
                        progress.update(
                            task,
                            completed=completion,
                            description=f"Monitoring {benchmark_run_id} ({status.completed_tasks}/{status.total_tasks} tasks)",
                        )

                    # Check if completed
                    if status.fully_complete:
                        typer.echo(f"\n✅ Benchmark run completed: {benchmark_run_id}")
                        break

                    time.sleep(refresh_interval)

        except KeyboardInterrupt:
            typer.echo("\n\n⏹️  Monitoring stopped")
        except Exception as e:
            typer.echo(f"❌ Error: {e}", err=True)
            raise typer.Exit(1)


@app.command("cancel")
def cancel_benchmark_run(
    benchmark_run_id: Annotated[str, typer.Argument(help="Benchmark run ID to cancel")],
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Show information about cancelling a benchmark run."""
    typer.echo("⚠️  Benchmark run cancellation is not supported through Ocean CLI.")
    typer.echo(
        "Please use the benchmark service API directly or contact your administrator."
    )
    typer.echo(f"Benchmark run ID: {benchmark_run_id}")
    typer.echo("\nTo cancel a benchmark run, use the benchmark service API:")
    typer.echo("POST /cancel-benchmark-run")
    typer.echo('{"benchmark_run_id": "' + benchmark_run_id + '"}')


def _print_detailed_status(status: BenchmarkRun):
    """Print detailed status information."""
    typer.echo(f"\n📊 Benchmark Run: {status.benchmark_run_id}")
    typer.echo(f"Type: {status.benchmark_type}")
    typer.echo(f"Status: {status.status.value if status.status else 'Unknown'}")
    typer.echo(f"Created: {status.created_at}")
    typer.echo(f"Updated: {status.updated_at}")

    typer.echo("\n📈 Task Information:")
    typer.echo(f"  Total task runs: {len(status.task_runs)}")
    for task_run in status.task_runs:
        typer.echo(f"  - {task_run.task_id}: {task_run.task_repeat_count} repeats")

    if status.agent_commit_id:
        typer.echo(f"\n🔗 Agent commit: {status.agent_commit_id}")

    if status.api_url:
        typer.echo(f"API URL: {status.api_url}")

    if status.status_by_execution_id:
        typer.echo("\n📋 Execution Statuses:")
        for exec_id, exec_status in status.status_by_execution_id.items():
            typer.echo(f"  {exec_id}: {exec_status.value}")

    if status.metadata:
        typer.echo("\n📋 Metadata:")
        for key, value in status.metadata.items():
            typer.echo(f"  {key}: {value}")


def _print_table_status(status: BenchmarkRun):
    """Print status in table format."""
    table = Table(
        title=f"📊 Benchmark Run: {status.benchmark_run_id}",
        show_header=True,
        header_style="bold cyan",
        box=box.SIMPLE,
    )

    table.add_column("Property", style="yellow")
    table.add_column("Value", style="green")

    table.add_row("Type", status.benchmark_type)
    table.add_row("Status", status.status.value if status.status else "Unknown")
    table.add_row("Task Runs", str(len(status.task_runs)))
    table.add_row("Created", status.created_at)
    table.add_row("Updated", status.updated_at)

    if status.agent_commit_id:
        table.add_row("Agent Commit", status.agent_commit_id)

    if status.api_url:
        table.add_row("API URL", status.api_url)

    console.print(table)


def _print_runs_table(runs: List[BenchmarkRunResponse]):
    """Print benchmark runs in table format."""
    if not runs:
        typer.echo("No benchmark runs found")
        return

    table = Table(
        title="📊 Benchmark Runs",
        show_header=True,
        header_style="bold cyan",
        box=box.SIMPLE,
    )

    table.add_column("Run ID", style="yellow", overflow="ellipsis")
    table.add_column("Type", style="magenta")
    table.add_column("Status", style="green")
    table.add_column("Tasks", justify="right", style="blue")
    table.add_column("Completed", justify="right", style="cyan")
    table.add_column("Created", style="dim")

    for run in runs:
        created_str = run.created_at[:16] if run.created_at else "Unknown"
        status_str = run.status.value if run.status else "Unknown"

        table.add_row(
            run.benchmark_run_id,
            run.benchmark_type,
            status_str,
            str(len(run.task_runs)),
            str(sum(tr.task_repeat_count for tr in run.task_runs)),
            created_str,
        )

    console.print(table)
    console.print(f"\n[bold]Total:[/bold] {len(runs)} benchmark runs")
