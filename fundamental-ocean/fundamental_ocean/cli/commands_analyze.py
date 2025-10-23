"""Analyze commands for running the Kraken Agent workflow."""

from typing import Optional
import typer  # type: ignore
from typing_extensions import Annotated
from rich.console import Console  # type: ignore
from rich.panel import Panel  # type: ignore
from fundamental_ocean.analyze.kraken_client import KrakenAgentClient
from fundamental_ocean.cli.types import ProfileOption, ConfigOption

app = typer.Typer(help="Run Kraken analysis workflow", no_args_is_help=True)
console = Console()

@app.command(name="benchmark-task")
def benchmark_task(
    benchmark_run_id: Annotated[str, typer.Argument(help="Benchmark run ID")],
    task_id: Annotated[str, typer.Argument(help="Task ID")],
    model_name: Annotated[
        Optional[str], typer.Option("--model", help="Model name to use")
    ] = None,
):
    """Analyze per-task benchmark results."""
    try:
        console.print(
            Panel(
                "Analyzing benchmark task...",
                title="Kraken Summary",
                border_style="blue",
            )
        )
        console.print(f"Benchmark Run ID: {benchmark_run_id}")
        console.print(f"Task ID: {task_id}")
        # Validate benchmark run ID
        if not benchmark_run_id or benchmark_run_id.strip() == "":
            console.print(
                "[bold red]Error: Benchmark run ID is required for task analysis[/bold red]"
            )
            console.print(
                "The analysis workflow needs a valid benchmark run ID to access research files."
            )
            console.print("Usage: ocean analyze benchmark-task <benchmark_id> <task_id>")
            raise typer.Exit(1)

        if model_name:
            console.print(f"Model: {model_name}")
        else:
            console.print("Using default model: claude-sonnet-4-5-20250929")
            model_name = "claude-sonnet-4-5-20250929"

        # Initialize the Kraken Agent Client
        console.print(f"Initializing Kraken Agent with model: {model_name}")
        console.print("Connecting to ocean-kraken environment...")
        agent = KrakenAgentClient(model_name=model_name, console=console)

        # Run the complete analysis workflow
        console.print("\n[bold blue]Starting task analysis...[/bold blue]")

        # Execute the analysis using the deployed function
        result = agent.task_process(
            benchmark_run_id=benchmark_run_id, task_id=task_id
        )

        # Display results
        console.print("\n[bold green]Task analysis completed![/bold green]")
        console.print(Panel(result, title="Benchmark Task", border_style="green"))

    except Exception as e:
        console.print(f"[bold red]Error running analysis: {e}[/bold red]")
        raise typer.Exit(1)


@app.command()
def summary(
    benchmark_run_id: Annotated[str, typer.Argument(help="Benchmark run ID")],
    model_name: Annotated[
        Optional[str], typer.Option("--model", help="Model name to use")
    ] = None,
):
    """Generate a comprehensive summary analysis for a benchmark run."""
    try:
        console.print(
            Panel(
                "Generating benchmark summary...",
                title="Kraken Agent Summary",
                border_style="blue",
            )
        )
        console.print(f"Benchmark Run ID: {benchmark_run_id}")

        # Validate benchmark run ID
        if not benchmark_run_id or benchmark_run_id.strip() == "":
            console.print(
                "[bold red]Error: Benchmark run ID is required for analysis[/bold red]"
            )
            console.print(
                "The analysis workflow needs a valid benchmark run ID to access research files."
            )
            console.print("Usage: ocean analyze summary <benchmark_id>")
            raise typer.Exit(1)

        if model_name:
            console.print(f"Model: {model_name}")
        else:
            console.print("Using default model: claude-sonnet-4-5-20250929")
            model_name = "claude-sonnet-4-5-20250929"

        # Initialize the Kraken Agent Client
        console.print(f"Initializing Kraken Agent with model: {model_name}")
        console.print("Connecting to ocean-kraken environment...")
        agent = KrakenAgentClient(model_name=model_name, console=console)

        # Run the complete analysis workflow
        console.print("\n[bold blue]Starting summary analysis...[/bold blue]")

        # Execute the analysis using the deployed function
        result = agent.summary_process(
            benchmark_run_id=benchmark_run_id
        )
        # Display results
        console.print("\n[bold green]Summary analysis completed![/bold green]")
        console.print(Panel(result, title="Benchmark Summary", border_style="green"))

    except Exception as e:
        console.print(f"[bold red]Error running analysis: {e}[/bold red]")
        raise typer.Exit(1)


@app.command(name="trace")
def trace(
    trace_id: Annotated[str, typer.Argument(help="Trace ID to analyze")],
    model_name: Annotated[
        Optional[str], typer.Option("--model", help="Model name to use")
    ] = None,
):
    """Analyze a single trace."""
    try:
        console.print(
            Panel(
                "Analyzing single trace...",
                title="Kraken Trace Analysis",
                border_style="blue",
            )
        )
        console.print(f"Trace ID: {trace_id}")

        # Validate trace ID
        if not trace_id or trace_id.strip() == "":
            console.print(
                "[bold red]Error: Trace ID is required for analysis[/bold red]"
            )
            console.print("Usage: ocean analyze trace <trace_id>")
            raise typer.Exit(1)

        if model_name:
            console.print(f"Model: {model_name}")
        else:
            console.print("Using default model: claude-sonnet-4-5-20250929")
            model_name = "claude-sonnet-4-5-20250929"

        # Initialize the Kraken Agent Client
        console.print(f"Initializing Kraken Agent with model: {model_name}")
        console.print("Connecting to ocean-kraken environment...")
        agent = KrakenAgentClient(model_name=model_name, console=console)

        # Run the complete analysis workflow
        console.print("\n[bold blue]Starting trace analysis...[/bold blue]")

        # Execute the analysis using the deployed function
        result = agent.trace_process(trace_id=trace_id)

        # Display results
        console.print("\n[bold green]Trace analysis completed![/bold green]")
        console.print(Panel(result, title="Trace Analysis", border_style="green"))

    except Exception as e:
        console.print(f"[bold red]Error running analysis: {e}[/bold red]")
        raise typer.Exit(1)
