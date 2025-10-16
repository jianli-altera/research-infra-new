"""Database query commands."""

import json
import uuid
from typing import Optional

import typer  # type: ignore
from rich import box  # type: ignore
from rich.console import Console  # type: ignore
from rich.table import Table  # type: ignore
from typing_extensions import Annotated

from fundamental_ocean.cli.format import format_output
from fundamental_ocean.cli.summary import (
    print_analysis_summary,
    print_execution_summary,
    print_task_summary,
    print_verification_summary,
)
from fundamental_ocean.cli.types import ConfigOption, ProfileOption
from fundamental_ocean.core.ocean import Ocean

app = typer.Typer(help="Query database (display results)", no_args_is_help=True)
console = Console()


@app.command("executions")
def executions(
    execution_id: Annotated[Optional[str], typer.Option("--id")] = None,
    benchmark_run_id: Annotated[
        Optional[str], typer.Option("--benchmark-run-id", "-r")
    ] = None,
    task_id: Annotated[Optional[str], typer.Option("--task")] = None,
    agent_name: Annotated[Optional[str], typer.Option("--agent")] = None,
    code_execution_environment: Annotated[Optional[str], typer.Option("--env")] = None,
    min_score: Annotated[Optional[float], typer.Option("--min-score")] = None,
    filter: Annotated[Optional[str], typer.Option("--filter", "-f")] = None,
    limit: Annotated[Optional[int], typer.Option("--limit", "-n")] = None,
    include_fields: Annotated[
        Optional[str],
        typer.Option(
            "--include-fields", "-i", help="Comma-separated list of fields to include"
        ),
    ] = None,
    format: Annotated[str, typer.Option("--format")] = "table",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Query execution traces."""
    with Ocean(profile=profile, config_path=config) as ocean:
        # Parse comma-separated string into list
        include_fields_list = (
            [field.strip() for field in include_fields.split(",")]
            if include_fields
            else None
        )
        # If execution_id provided, use get() for direct lookup
        if execution_id:
            # Validate UUID format
            try:
                uuid.UUID(execution_id)
            except ValueError:
                typer.echo(
                    f"❌ Invalid execution ID format: '{execution_id}'\n"
                    f"   Expected: UUID format (e.g., 'abc123e4-5678-90ab-cdef-1234567890ab')",
                    err=True,
                )
                raise typer.Exit(1)

            try:
                result = ocean.executions.get(execution_id=execution_id)
                if not result:
                    typer.echo(
                        f"❌ Execution with ID '{execution_id}' not found", err=True
                    )
                    raise typer.Exit(1)
                results = [result]
            except Exception as e:
                typer.echo(f"❌ Error retrieving execution: {e}", err=True)
                raise typer.Exit(1)

        else:
            results = ocean.executions.query(
                benchmark_run_id=benchmark_run_id,
                task_id=task_id,
                agent_name=agent_name,
                code_execution_environment=code_execution_environment,
                min_score=min_score,
                filter=filter,
                limit=limit,
                include_fields=include_fields_list,
            )

        output = format_output(results, format)
        typer.echo(output)

    print_execution_summary(
        results,
        {
            "benchmark_run_id": benchmark_run_id,
            "task_id": task_id,
            "agent_name": agent_name,
            "code_execution_environment": code_execution_environment,
            "min_score": min_score,
            "filter": filter,
        },
    )


@app.command("tasks")
def tasks(
    task_id: Annotated[Optional[str], typer.Option("--task")] = None,
    source: Annotated[Optional[str], typer.Option("--source")] = None,
    split: Annotated[Optional[str], typer.Option("--split")] = None,
    filter: Annotated[Optional[str], typer.Option("--filter", "-f")] = None,
    limit: Annotated[Optional[int], typer.Option("--limit", "-n")] = None,
    download_files: Annotated[
        bool,
        typer.Option("--download-files", help="Download initial and reference files"),
    ] = False,
    output_dir: Annotated[
        Optional[str],
        typer.Option("--output-dir", "-o", help="Directory to save downloaded files"),
    ] = None,
    format: Annotated[str, typer.Option("--format")] = "table",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Query benchmark tasks."""
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.tasks.query(
            task_id=task_id,
            source=source,
            split=split,
            filter=filter,
            limit=limit,
            download_files=download_files,
            output_dir=output_dir,
        )

        output = format_output(results, format)
        typer.echo(output)

    print_task_summary(
        results,
        {
            "task_id": task_id,
            "source": source,
            "split": split,
            "filter": filter,
        },
    )


@app.command("analyses")
def analyses(
    task_id: Annotated[Optional[str], typer.Option("--task")] = None,
    benchmark_run_id: Annotated[
        Optional[str], typer.Option("--benchmark-run-id", "-r")
    ] = None,
    trace_ids: Annotated[Optional[list[str]], typer.Option("--traces")] = None,
    format: Annotated[str, typer.Option("--format")] = "table",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Query execution analyses."""
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.analyses.query(
            task_id=task_id,
            benchmark_run_id=benchmark_run_id,
            trace_ids=trace_ids,
        )
        output = format_output(results, format)
        typer.echo(output)
        print_analysis_summary(
            results,
            {
                "task_id": task_id,
                "benchmark_run_id": benchmark_run_id,
                "trace_ids": trace_ids,
            },
        )


@app.command("verifications")
def verifications(
    trace_id: Annotated[Optional[str], typer.Option("--trace")] = None,
    task_id: Annotated[Optional[str], typer.Option("--task")] = None,
    benchmark_run_id: Annotated[
        Optional[str], typer.Option("--benchmark-run-id", "-r")
    ] = None,
    min_score: Annotated[Optional[float], typer.Option("--min-score")] = None,
    filter: Annotated[Optional[str], typer.Option("--filter", "-f")] = None,
    limit: Annotated[Optional[int], typer.Option("--limit", "-n")] = None,
    format: Annotated[str, typer.Option("--format")] = "table",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Query verification results."""
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.verifications.query(
            trace_id=trace_id,
            task_id=task_id,
            benchmark_run_id=benchmark_run_id,
            min_score=min_score,
            filter=filter,
            limit=limit,
        )

        output = format_output(results, format)
        typer.echo(output)

    print_verification_summary(
        results,
        {
            "trace_id": trace_id,
            "task_id": task_id,
            "benchmark_run_id": benchmark_run_id,
            "min_score": min_score,
            "filter": filter,
        },
    )


@app.command("raw")
def raw(
    query: Annotated[str, typer.Argument(help="SQL query to execute")],
    format: Annotated[str, typer.Option("--format")] = "table",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Execute raw SQL query."""
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.db.execute(query)

        output = format_output(results, format)
        typer.echo(output)


@app.command("count")
def count(
    benchmark_run_id: Annotated[
        Optional[str], typer.Option("--benchmark-run-id", "-r")
    ] = None,
    agent_name: Annotated[Optional[str], typer.Option("--agent")] = None,
    min_score: Annotated[Optional[float], typer.Option("--min-score")] = None,
    filter: Annotated[Optional[str], typer.Option("--filter", "-f")] = None,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Count executions matching filters."""
    with Ocean(profile=profile, config_path=config) as ocean:
        count_result = ocean.executions.count(
            benchmark_run_id=benchmark_run_id,
            agent_name=agent_name,
            min_score=min_score,
            filter=filter,
        )

        typer.echo(f"{count_result}")


@app.command("benchmark-runs")
def benchmark_runs(
    hours: Annotated[
        int, typer.Option("--hours", "-h", help="Number of hours to look back")
    ] = 24,
    format: Annotated[str, typer.Option("--format")] = "table",
    benchmark_run_id: Annotated[
        Optional[str], typer.Option("--benchmark-run-id")
    ] = None,
    task_id: Annotated[Optional[str], typer.Option("--task-id")] = None,
    limit: Annotated[Optional[int], typer.Option("--limit")] = None,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """List executions from the last N hours (default: 24 hours)."""
    with Ocean(profile=profile, config_path=config) as ocean:
        # Use the optimized list_benchmarks method for better performance
        execution_list = ocean.executions.list_benchmark_runs(
            hours=hours, benchmark_run_id=benchmark_run_id, task_id=task_id, limit=limit
        )

        if format == "json":
            output = []
            for execution in execution_list:
                # Convert Decimal to float for JSON serialization
                avg_score = execution.get("avg_verification_score")
                if avg_score is not None:
                    avg_score = float(avg_score)

                execution_data = {
                    "benchmark_run_id": execution.get("benchmark_run_id"),
                    "code_execution_environment": execution.get(
                        "code_execution_environment"
                    ),
                    "task_count": execution.get("task_count"),
                    "avg_verification_score": avg_score,
                }
                output.append(execution_data)
            typer.echo(json.dumps(output, indent=2))
        else:
            if not execution_list:
                typer.echo(
                    f"No executions found in the last {hours} hour{'s' if hours != 1 else ''}"
                )
                return

            table = Table(
                title=f"🚀 Executions (Last {hours} hour{'s' if hours != 1 else ''})",
                show_header=True,
                header_style="bold cyan",
                box=box.SIMPLE,
            )

            table.add_column(
                "Benchmark Run", style="magenta", no_wrap=True, min_width=50
            )
            table.add_column("Environment", style="cyan")
            table.add_column("Task Count", style="green", justify="right")
            table.add_column("Avg Verification Score", style="blue", justify="right")

            for execution in execution_list:
                # Extract task ID and benchmark run ID
                benchmark_run_id = execution.get("benchmark_run_id") or "N/A"

                table.add_row(
                    benchmark_run_id,
                    execution.get("code_execution_environment") or "N/A",
                    str(execution.get("task_count")) or "N/A",
                    str(execution.get("avg_verification_score")) or "N/A",
                )

            console.print(table)
            console.print(f"\n[bold]Total:[/bold] {len(execution_list)} executions")
