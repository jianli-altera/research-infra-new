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
def run(
    benchmark_run_id: Annotated[str, typer.Argument(help="Benchmark run ID")],
    instruction: Annotated[
        Optional[str],
        typer.Option("--instruction", "-i", help="Analysis instruction or query"),
    ] = None,
    model_name: Annotated[
        Optional[str], typer.Option("--model", help="Model name to use")
    ] = None,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Run the complete Ocean Agent analysis workflow (research + report)."""
    try:
        console.print(
            Panel(
                "Starting Ocean Agent analysis...",
                title="Ocean Agent",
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
            console.print(
                "Usage: ocean analyze <benchmark_id> [--instruction 'your instruction']"
            )
            raise typer.Exit(1)

        # Set default instruction if not provided
        if not instruction:
            instruction = f"Analyze the benchmark run {benchmark_run_id}"
            console.print(f"Using default instruction: {instruction}")
        else:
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
        console.print("\n[bold blue]Starting analysis workflow...[/bold blue]")

        # Execute the analysis using the deployed function
        result = agent.process(
            instruction=instruction, benchmark_run_id=benchmark_run_id
        )

        # Display results
        console.print("\n[bold green]Analysis completed![/bold green]")
        console.print(Panel(result, title="Analysis Results", border_style="green"))

    except Exception as e:
        console.print(f"[bold red]Error running analysis: {e}[/bold red]")
        raise typer.Exit(1)
