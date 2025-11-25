"""Test a single task CLI command."""

import os
import tempfile
from typing import Optional

import typer

from shortcut_sdk.tools.task_runner import run_task
from shortcut_sdk.utils import AVAILABLE_TASK_IDS

app = typer.Typer()


@app.command()
def main(
    task_id: str = typer.Argument(..., help="Task ID to test"),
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
    save_output: Optional[str] = typer.Option(
        None,
        "--save-output",
        help="Save output file to this path",
    ),
    no_verify: bool = typer.Option(
        False,
        "--no-verify",
        help="Skip verification step",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Show verbose output",
    ),
) -> None:
    """
    Test a single task by name.

    \b
    Examples:
      shortcut test-task type_1
      shortcut test-task Agios_FY22_FY29_Cash_Burn --timeout 600
      shortcut test-task type_1 --save-output result.xlsx

    \b
    Available tasks:
      {tasks}
    """.format(tasks="\n  ".join(f"- {task}" for task in AVAILABLE_TASK_IDS))

    # Validate task ID
    if task_id not in AVAILABLE_TASK_IDS:
        typer.echo(f"Error: Invalid task ID: {task_id}", err=True)
        typer.echo("\nAvailable tasks:", err=True)
        for task in AVAILABLE_TASK_IDS:
            typer.echo(f"  - {task}", err=True)
        raise typer.Exit(code=1)

    # Get URLs
    final_base_url = base_url or os.environ.get("BASE_URL", "http://localhost:3000/api")
    benchmark_api_url = os.environ.get(
        "BENCHMARK_API_URL",
        "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run",
    )
    verification_api_url = (
        None
        if no_verify
        else os.environ.get(
            "VERIFICATION_API_URL",
            "https://shortcut-longdev--prod-verification-api-verification-api.modal.run",
        )
    )

    try:
        typer.echo(f"Testing task: {task_id}")
        typer.echo(f"Server: {final_base_url}\n")

        # Use temporary directory if save_output not specified
        output_dir = None
        if save_output:
            output_dir = tempfile.mkdtemp()

        # Use the composable run_task function!
        result = run_task(
            base_url=final_base_url,
            benchmark_api_url=benchmark_api_url,
            task_id=task_id,
            verification_api_url=verification_api_url,
            timeout=timeout,
            save_output=bool(save_output or output_dir),
            output_dir=output_dir or tempfile.gettempdir(),
            verbose=True,
        )

        # Check result
        if not result.success:
            typer.echo(f"\n❌ Task test failed: {result.error}", err=True)
            raise typer.Exit(code=1)

        # Show results
        typer.echo("\n✅ Task test completed!")
        typer.echo(f"   Session ID: {result.session_id}")
        typer.echo(f"   Query ID:   {result.query_id}")
        typer.echo(f"   Duration:   {result.duration_ms / 1000:.1f}s")

        if not no_verify:
            typer.echo(f"   Verified:   {result.verified}")
            if result.score is not None:
                typer.echo(f"   Score:      {result.score:.2f}")

            if not result.verified:
                typer.echo("\n   ⚠️  Verification failed!", err=True)
                raise typer.Exit(code=1)

        # Save output if requested
        if save_output and result.output_file:
            import shutil

            shutil.copy2(result.output_file, save_output)
            typer.echo(f"\n   Output saved to: {save_output}")

        # Clean up temp directory
        if output_dir and not save_output:
            import shutil

            shutil.rmtree(output_dir, ignore_errors=True)

    except KeyboardInterrupt:
        typer.echo("\n\n⚠️  Test interrupted by user", err=True)
        raise typer.Exit(code=130)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"\n\n❌ Task test failed: {e}", err=True)
        if verbose:
            import traceback

            traceback.print_exc()
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
