"""Analyze commands for running the Ocean Agent workflow."""

from typing import Optional
import typer  # type: ignore
from typing_extensions import Annotated
from rich.console import Console  # type: ignore
from rich.panel import Panel  # type: ignore
from fundamental_ocean.analyze.kraken import ModalOceanAgentClient
from fundamental_ocean.cli.types import ProfileOption, ConfigOption

app = typer.Typer(help="Run Ocean Agent analysis workflow", no_args_is_help=True)
console = Console()


@app.command()
def summary(
    benchmark_run_id: Annotated[str, typer.Argument(help="Benchmark run ID")],
    model_name: Annotated[
        Optional[str], typer.Option("--model", help="Model name to use")
    ] = None,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Generate a comprehensive summary analysis for a benchmark run."""
    try:
        console.print(
            Panel(
                "Generating benchmark summary...",
                title="Ocean Agent Summary",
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

        # Set instruction for summary analysis
        instruction = f"Analyze the benchmark run {benchmark_run_id}"
        console.print(f"Instruction: {instruction}")

        if model_name:
            console.print(f"Model: {model_name}")
        else:
            console.print("Using default model: claude-sonnet-4-5-20250929")
            model_name = "claude-sonnet-4-5-20250929"

        # Initialize the Modal Ocean Agent Client
        console.print(f"Initializing Modal Ocean Agent with model: {model_name}")
        console.print("Connecting to ocean-kraken environment...")
        agent = ModalOceanAgentClient(model_name=model_name)

        # Run the complete analysis workflow
        console.print("\n[bold blue]Starting summary analysis...[/bold blue]")

        # Execute the analysis using the deployed function
        result = agent.process(
            instruction=instruction, benchmark_run_id=benchmark_run_id
        )

        # Display results
        console.print("\n[bold green]Summary analysis completed![/bold green]")
        console.print(Panel(result, title="Benchmark Summary", border_style="green"))

    except Exception as e:
        console.print(f"[bold red]Error running analysis: {e}[/bold red]")
        raise typer.Exit(1)
