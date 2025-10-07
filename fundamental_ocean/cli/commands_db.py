"""Database query commands."""

from typing import Optional
import typer  # type: ignore
from typing_extensions import Annotated

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.cli.format import format_output
from fundamental_ocean.cli.summary import (
    print_execution_summary,
    print_task_summary,
    print_verification_summary,
)
from fundamental_ocean.cli.types import ProfileOption, ConfigOption

app = typer.Typer(help="Query database (display results)", no_args_is_help=True)


@app.command("executions")
def executions(
    benchmark_run_id: Annotated[
        Optional[str], typer.Option("--benchmark-run-id", "-r")
    ] = None,
    task_id: Annotated[Optional[str], typer.Option("--task")] = None,
    agent_name: Annotated[Optional[str], typer.Option("--agent")] = None,
    code_execution_environment: Annotated[Optional[str], typer.Option("--env")] = None,
    min_score: Annotated[Optional[float], typer.Option("--min-score")] = None,
    filter: Annotated[Optional[str], typer.Option("--filter", "-f")] = None,
    limit: Annotated[Optional[int], typer.Option("--limit", "-n")] = None,
    format: Annotated[str, typer.Option("--format")] = "table",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Query execution traces."""
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.executions.query(
            benchmark_run_id=benchmark_run_id,
            task_id=task_id,
            agent_name=agent_name,
            code_execution_environment=code_execution_environment,
            min_score=min_score,
            filter=filter,
            limit=limit,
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
