"""Load testing CLI command."""

import os
import sys
import time
from typing import Optional

import typer

from shortcut_sdk.tools.load_test import print_load_test_summary, run_load_test
from shortcut_sdk.utils import AVAILABLE_TASK_IDS

app = typer.Typer()


@app.command()
def main(
    count: int = typer.Option(
        20,
        "--count",
        "-n",
        help="Number of concurrent tests to run",
    ),
    tasks: Optional[str] = typer.Option(
        None,
        "--tasks",
        "-t",
        help="Comma-separated list of task IDs (default: all tasks)",
    ),
    agent_run_timeout: int = typer.Option(
        300,
        "--agent-run-timeout",
        help="Query completion timeout in seconds",
    ),
    agent_url: Optional[str] = typer.Option(
        None,
        "--agent-url",
        help="Custom agent URL to use for query execution",
    ),
    data_dir: str = typer.Option(
        "downloads",
        "--data-dir",
        help="Directory to save test data",
    ),
    no_save: bool = typer.Option(
        False,
        "--no-save",
        help="Don't save any files (overrides --data-dir)",
    ),
    base_url: Optional[str] = typer.Option(
        None,
        "--base-url",
        help="Server URL to test against (overrides BASE_URL env var)",
    ),
    benchmark_api_url: Optional[str] = typer.Option(
        None,
        "--benchmark-api-url",
        help="Benchmark service URL (overrides BENCHMARK_API_URL env var)",
    ),
    verification_api_url: Optional[str] = typer.Option(
        None,
        "--verification-api-url",
        help="Verification service URL (overrides VERIFICATION_API_URL env var)",
    ),
    max_workers: Optional[int] = typer.Option(
        None,
        "--max-workers",
        help="Maximum number of concurrent workers",
    ),
) -> None:
    """
    Run concurrent query verification load tests.

    \b
    Examples:
      shortcut load-test
      shortcut load-test --count 10
      shortcut load-test --tasks type_1,type_2,type_3
      shortcut load-test --count 15 --tasks type_1,type_2
      shortcut load-test --agent-run-timeout 600
      shortcut load-test --data-dir ./test-results

    \b
    Environment Variables:
      BASE_URL                  Server URL (default: http://localhost:3000)
      BENCHMARK_API_URL         Benchmark service URL
      VERIFICATION_API_URL      Verification service URL

    \b
    Available tasks:
      {tasks}
    """.format(
        tasks=", ".join(AVAILABLE_TASK_IDS)
    )

    # Get URLs from args or environment
    final_base_url = base_url or os.environ.get("BASE_URL", "http://localhost:3000/api")
    final_benchmark_api_url = benchmark_api_url or os.environ.get(
        "BENCHMARK_API_URL",
        "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run",
    )
    final_verification_api_url = verification_api_url or os.environ.get(
        "VERIFICATION_API_URL",
        "https://shortcut-longdev--prod-verification-api-verification-api.modal.run",
    )

    # Parse task IDs
    task_ids = None
    if tasks:
        task_ids = [t.strip() for t in tasks.split(",")]

        # Validate task IDs
        invalid_tasks = [tid for tid in task_ids if tid not in AVAILABLE_TASK_IDS]
        if invalid_tasks:
            typer.echo(
                f"Error: Invalid task IDs: {', '.join(invalid_tasks)}",
                err=True,
            )
            typer.echo(f"Valid tasks: {', '.join(AVAILABLE_TASK_IDS)}", err=True)
            raise typer.Exit(code=1)

    # Determine data directory
    final_data_dir = None if no_save else data_dir

    try:
        # Run load test
        start_time = time.time()

        results = run_load_test(
            base_url=final_base_url,
            benchmark_api_url=final_benchmark_api_url,
            verification_api_url=final_verification_api_url,
            count=count,
            task_ids=task_ids,
            agent_run_timeout=agent_run_timeout,
            data_dir=final_data_dir,
            agent_url=agent_url,
            max_workers=max_workers,
        )

        end_time = time.time()
        duration = end_time - start_time

        # Print summary
        print_load_test_summary(results, duration, final_data_dir)

        # Exit with error if any tests failed
        failed = [r for r in results if not r.success]
        if failed:
            raise typer.Exit(code=1)

    except KeyboardInterrupt:
        typer.echo("\n\n⚠️  Load test interrupted by user", err=True)
        raise typer.Exit(code=130)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"\n\n❌ Load test failed: {e}", err=True)
        import traceback

        traceback.print_exc()
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
