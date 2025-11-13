"""Run agent on local file CLI command."""

import os
from pathlib import Path
from typing import Optional

import typer

from shortcut_sdk.operations import run_agent_with_file

app = typer.Typer()


@app.command()
def main(
    input_file: str = typer.Argument(..., help="Local Excel file to upload (.xlsx)"),
    query: str = typer.Argument(..., help="Query to run with the agent"),
    output: str = typer.Option(..., "--output", "-o", help="Output file path"),
    base_url: Optional[str] = typer.Option(
        None,
        "--base-url",
        help="Server URL (default: http://localhost:3000 or BASE_URL env var)",
    ),
    timeout: int = typer.Option(
        300,
        "--timeout",
        help="Query timeout in seconds",
    ),
    agent_url: Optional[str] = typer.Option(
        None,
        "--agent-url",
        help="Custom agent URL",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Show verbose output including query status updates",
    ),
) -> None:
    """
    Upload local file, run query with agent, download result.

    \b
    Examples:
      shortcut run-agent input.xlsx "Calculate the sum of column A" -o output.xlsx
      shortcut run-agent data.xlsx "Create a pivot table" -o result.xlsx --timeout 600
      shortcut run-agent sheet.xlsx "Format cells in red" -o out.xlsx --verbose

    \b
    This command:
      1. Uploads your local Excel file to the server
      2. Runs the agent with your query
      3. Waits for completion
      4. Downloads the result
    """

    # Validate input file
    input_path = Path(input_file)
    if not input_path.exists():
        typer.echo(f"Error: Input file not found: {input_file}", err=True)
        raise typer.Exit(code=1)

    if input_path.suffix.lower() != ".xlsx":
        typer.echo("Error: Input file must be .xlsx format", err=True)
        raise typer.Exit(code=1)

    # Get base URL
    final_base_url = base_url or os.environ.get("BASE_URL", "http://localhost:3000/api")

    try:
        typer.echo(f"Running agent on: {input_file}")
        typer.echo(f"Query: {query}")
        typer.echo(f"Server: {final_base_url}\n")

        # Get file size before upload
        file_size = input_path.stat().st_size / 1024  # KB
        typer.echo(f"1. Uploading {input_path.name} ({file_size:.1f} KB)...")

        if verbose:
            typer.echo(f"   Query: {query}")
            if agent_url:
                typer.echo(f"   Agent URL: {agent_url}")

        typer.echo(f"\n2. Running agent query (timeout: {timeout}s)...")

        # Use the composable operation!
        result = run_agent_with_file(
            base_url=final_base_url,
            input_file=str(input_path),
            query=query,
            output_file=output,
            agent_url=agent_url,
            timeout=timeout,
            verbose=verbose,
        )

        duration_ms = result.get("durationMs", 0)
        typer.echo(f"   ✓ Completed in {duration_ms / 1000:.1f}s")

        # Get output file size
        output_size = Path(output).stat().st_size / 1024  # KB
        typer.echo(f"\n3. Result saved to: {output} ({output_size:.1f} KB)")

        typer.echo("\n✅ Agent run completed!")
        typer.echo(f"   Session ID: {result['sessionId']}")
        typer.echo(f"   Query ID:   {result['queryId']}")
        typer.echo(f"   Input:      {input_file}")
        typer.echo(f"   Output:     {output}")

    except KeyboardInterrupt:
        typer.echo("\n\n⚠️  Agent run interrupted by user", err=True)
        raise typer.Exit(code=130)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"\n\n❌ Agent run failed: {e}", err=True)
        if verbose:
            import traceback

            traceback.print_exc()
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
