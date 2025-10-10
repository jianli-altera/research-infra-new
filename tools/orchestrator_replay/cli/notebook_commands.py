"""Notebook replay and verification commands."""

import json
import time
import uuid
from pathlib import Path
from typing import List, Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from typing_extensions import Annotated

from tools.orchestrator_replay.generators import (
    CodeListGenerator,
    InteractiveGenerator,
    NotebookReplayGenerator,
)
from tools.orchestrator_replay.notebook import (
    replay_with_generator,
    verify_run,
)
from tools.orchestrator_replay.session import get_sandbox_status

# Initialize Rich console
console = Console()

# Create run subcommand app
run_app = typer.Typer(
    help="Run notebook replays and verify results",
    no_args_is_help=True,
)


def generate_run_id(prefix: str = "run") -> str:
    """Generate a meaningful run ID with UUID suffix.

    Args:
        prefix: Prefix for the run ID (e.g., 'notebook', 'interactive', 'codelist')

    Returns:
        Generated run ID in format: {prefix}_{timestamp}_{short_uuid}
    """
    timestamp = int(time.time())
    short_uuid = str(uuid.uuid4())[:8]
    return f"{prefix}_{timestamp}_{short_uuid}"


def determine_session_management(
    task_id: str, run_id: str, keep_session: bool, timeout: int = 300
) -> tuple[bool, bool, str]:
    """Determine session management flags based on existing session status.

    Args:
        task_id: Task ID for the session
        run_id: Run ID for the session
        keep_session: Whether user wants to keep session alive after execution
        timeout: HTTP timeout for session check

    Returns:
        Tuple of (init_session, cleanup_session, status_message)
    """
    import httpx

    # Check if session already exists
    try:
        with httpx.Client(timeout=timeout) as client:
            status = get_sandbox_status(client, run_id, task_id)

            if status.get("exists", False):
                # Session exists - reuse it
                init_session = False
                cleanup_session = not keep_session
                status_message = "[green]Reusing existing session[/green]"
                if status.get("cells_executed", 0) > 0:
                    status_message += f" ({status['cells_executed']} cells executed)"
            else:
                # Session doesn't exist - create new one
                init_session = True
                cleanup_session = not keep_session
                status_message = "[blue]Creating new session[/blue]"

    except Exception as e:
        # If we can't check status, assume we need to create a new session
        console.print(
            f"[yellow]Warning: Could not check session status ({e}), assuming new session needed[/yellow]"
        )
        init_session = True
        cleanup_session = not keep_session
        status_message = "[blue]Creating new session[/blue] (status check failed)"

    return init_session, cleanup_session, status_message


@run_app.command(
    "notebook",
    epilog="""Examples:\n
  # One-off execution with auto-generated run ID\n
  orch-replay run notebook my_task notebook.ipynb\n
  \n
  # With options and specific run ID\n
  orch-replay run notebook my_task notebook.ipynb --run-id my_run --start 5 --end 10\n
  \n
  # Create session and keep it alive\n
  orch-replay run notebook my_task notebook.ipynb --keep-session\n
  \n
  # Reuse existing session (specify same run ID)\n
  orch-replay run notebook my_task another_notebook.ipynb --run-id my_run\n""",
)
def run_notebook(
    task_id: Annotated[str, typer.Argument(help="Task ID for the sandbox")],
    notebook_path: Annotated[Path, typer.Argument(help="Path to the .ipynb file")],
    run_id: Annotated[
        Optional[str],
        typer.Option(
            "--run-id", help="Run ID for the sandbox (auto-generated if not provided)"
        ),
    ] = None,
    start_cell: Annotated[
        int, typer.Option("--start", "-s", help="Starting cell index (0-based)")
    ] = 0,
    end_cell: Annotated[
        Optional[int], typer.Option("--end", "-e", help="Ending cell index (inclusive)")
    ] = None,
    skip_markdown: Annotated[
        bool,
        typer.Option("--skip-markdown/--include-markdown", help="Skip markdown cells"),
    ] = True,
    stop_on_end: Annotated[
        bool,
        typer.Option(
            "--stop-on-end", help="Stop when encountering 'should_continue: end'"
        ),
    ] = False,
    timeout: Annotated[
        int, typer.Option("--timeout", "-t", help="HTTP timeout in seconds")
    ] = 300,
    keep_session: Annotated[
        bool, typer.Option("--keep-session", help="Keep session alive after execution")
    ] = False,
):
    """Execute a notebook using the generator API.

    This demonstrates how to use the NotebookReplayGenerator with the
    generic replay_with_generator function. Sessions are automatically
    reused if they already exist.
    """
    if not notebook_path.exists():
        console.print(f"[red]Error: Notebook not found: {notebook_path}[/red]")
        raise typer.Exit(code=1)

    # Generate run_id if not provided
    if run_id is None:
        run_id = generate_run_id("notebook")

    # Determine session management based on existing session
    init_session, cleanup_session, status_message = determine_session_management(
        task_id, run_id, keep_session, timeout
    )

    console.print(
        Panel(
            f"[bold blue]Generator Notebook Execution[/bold blue]\n\n"
            f"[cyan]Generator:[/cyan] NotebookReplayGenerator\n"
            f"[cyan]Notebook:[/cyan] {notebook_path}\n"
            f"[cyan]Task ID:[/cyan] {task_id}\n"
            f"[cyan]Run ID:[/cyan] {run_id}\n"
            f"[cyan]Cell range:[/cyan] {start_cell} to {end_cell or 'end'}\n"
            f"[cyan]Skip markdown:[/cyan] {skip_markdown}\n"
            f"[cyan]Stop on 'end':[/cyan] {stop_on_end}\n"
            f"[cyan]Session:[/cyan] {status_message}\n"
            f"[cyan]Keep session:[/cyan] {keep_session}",
            title="Execution Setup",
            border_style="blue",
        )
    )
    console.print()

    try:
        # Create notebook generator
        generator = NotebookReplayGenerator(
            notebook_path=notebook_path,
            start_cell=start_cell,
            end_cell=end_cell,
            skip_markdown=skip_markdown,
            stop_on_end=stop_on_end,
        )

        # Execute using generator with determined session management
        result = replay_with_generator(
            task_id=task_id,
            run_id=run_id,
            generator=generator,
            timeout=timeout,
            init_session=init_session,
            cleanup_session=cleanup_session,
        )

        if result:
            console.print("\n[green]✅ Execution completed successfully![/green]")
            console.print(f"[cyan]Run ID:[/cyan] {result}")
            if keep_session:
                console.print(
                    f"\n[yellow]Warning: Session {run_id} is still active[/yellow]"
                )
                console.print("To stop it, run:")
                console.print(
                    f"  [dim]orch-replay session stop {task_id} {run_id}[/dim]"
                )
        else:
            console.print("\n[red]❌ Execution failed[/red]")
            raise typer.Exit(code=1)

    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user. Cleanup handled.[/yellow]")
        raise typer.Exit(code=130)
    except Exception as e:
        console.print(f"\n[red]Unexpected error: {e}[/red]")
        raise typer.Exit(code=1)


@run_app.command(
    "interactive",
    epilog="""Examples:\n
  # Start new interactive session with auto-generated run ID\n
  orch-replay run interactive my_task\n
  \n
  # Continue with existing session (specify same run ID)\n
  orch-replay run interactive my_task --run-id my_run --max-steps 20\n
  \n
  # Keep session alive for further use\n
  orch-replay run interactive my_task --keep-session\n""",
)
def run_interactive(
    task_id: Annotated[str, typer.Argument(help="Task ID for the sandbox")],
    run_id: Annotated[
        Optional[str],
        typer.Option(
            "--run-id", help="Run ID for the sandbox (auto-generated if not provided)"
        ),
    ] = None,
    max_steps: Annotated[
        int, typer.Option("--max-steps", "-n", help="Maximum number of steps")
    ] = 10,
    timeout: Annotated[
        int, typer.Option("--timeout", "-t", help="HTTP timeout in seconds")
    ] = 300,
    keep_session: Annotated[
        bool, typer.Option("--keep-session", help="Keep session alive after execution")
    ] = False,
):
    """Start an interactive code execution session.

    This allows you to enter code interactively and see results in real-time.
    Sessions are automatically reused if they already exist.
    """
    # Generate run_id if not provided
    if run_id is None:
        run_id = generate_run_id("interactive")

    # Determine session management based on existing session
    init_session, cleanup_session, status_message = determine_session_management(
        task_id, run_id, keep_session, timeout
    )

    console.print(
        Panel(
            f"[bold blue]Interactive Code Execution[/bold blue]\n\n"
            f"[cyan]Generator:[/cyan] InteractiveGenerator\n"
            f"[cyan]Task ID:[/cyan] {task_id}\n"
            f"[cyan]Run ID:[/cyan] {run_id}\n"
            f"[cyan]Max steps:[/cyan] {max_steps}\n"
            f"[cyan]Session:[/cyan] {status_message}\n"
            f"[cyan]Keep session:[/cyan] {keep_session}\n\n"
            f"[yellow]Instructions:[/yellow]\n"
            f"• Enter code line by line\n"
            f"• Empty line to execute current block\n"
            f"• Type 'quit' to exit",
            title="Interactive Session",
            border_style="blue",
        )
    )
    console.print()

    try:
        # Create interactive generator
        generator = InteractiveGenerator(max_steps=max_steps)

        # Execute interactively with determined session management
        result = replay_with_generator(
            task_id=task_id,
            run_id=run_id,
            generator=generator,
            timeout=timeout,
            init_session=init_session,
            cleanup_session=cleanup_session,
        )

        if result:
            console.print(
                "\n[green]✅ Interactive session completed successfully![/green]"
            )
            console.print(f"[cyan]Run ID:[/cyan] {result}")
            if keep_session:
                console.print(
                    f"\n[yellow]Warning: Session {run_id} is still active[/yellow]"
                )
        else:
            console.print("\n[red]❌ Interactive session failed[/red]")
            raise typer.Exit(code=1)

    except KeyboardInterrupt:
        console.print("\n[yellow]Interactive session interrupted by user.[/yellow]")
        raise typer.Exit(code=130)
    except Exception as e:
        console.print(f"\n[red]Unexpected error: {e}[/red]")
        raise typer.Exit(code=1)


@run_app.command(
    "code-list",
    epilog="""Examples:\n
  # Execute multiple code snippets\n
  orch-replay run code-list my_task --code "print('hello')" --code "print('world')"\n
  \n
  # Load from file with specific run ID\n
  orch-replay run code-list my_task --file code_snippets.txt --run-id my_run\n
  \n
  # Load from JSON file\n
  orch-replay run code-list my_task --json snippets.json\n""",
)
def run_code_list(
    task_id: Annotated[str, typer.Argument(help="Task ID for the sandbox")],
    run_id: Annotated[
        Optional[str],
        typer.Option(
            "--run-id", help="Run ID for the sandbox (auto-generated if not provided)"
        ),
    ] = None,
    code_file: Annotated[
        Optional[Path],
        typer.Option(
            "--file", "-f", help="File containing code snippets (one per line)"
        ),
    ] = None,
    code_json: Annotated[
        Optional[Path],
        typer.Option("--json", "-j", help="JSON file containing code snippets array"),
    ] = None,
    code: Annotated[
        Optional[List[str]],
        typer.Option(
            "--code", "-c", help="Code snippets to execute (can be used multiple times)"
        ),
    ] = None,
    step_prefix: Annotated[
        str, typer.Option("--prefix", "-p", help="Prefix for step IDs")
    ] = "step",
    timeout: Annotated[
        int, typer.Option("--timeout", "-t", help="HTTP timeout in seconds")
    ] = 300,
    keep_session: Annotated[
        bool, typer.Option("--keep-session", help="Keep session alive after execution")
    ] = False,
):
    """Execute a list of code snippets.

    Code can be provided via:
    - Multiple --code arguments
    - A text file with one snippet per line (--file)
    - A JSON file with an array of snippets (--json)
    """
    code_snippets = []

    # Collect code snippets from various sources
    if code:
        code_snippets.extend(code)

    if code_file:
        if not code_file.exists():
            console.print(f"[red]Error: Code file not found: {code_file}[/red]")
            raise typer.Exit(code=1)

        try:
            with open(code_file, "r") as f:
                file_snippets = [line.strip() for line in f if line.strip()]
                code_snippets.extend(file_snippets)
        except Exception as e:
            console.print(f"[red]Failed to read code file: {e}[/red]")
            raise typer.Exit(code=1)

    if code_json:
        if not code_json.exists():
            console.print(f"[red]Error: JSON file not found: {code_json}[/red]")
            raise typer.Exit(code=1)

        try:
            with open(code_json, "r") as f:
                json_data = json.load(f)
                if isinstance(json_data, list):
                    code_snippets.extend(json_data)
                else:
                    console.print(
                        "[red]JSON file must contain an array of code snippets[/red]"
                    )
                    raise typer.Exit(code=1)
        except Exception as e:
            console.print(f"[red]Failed to read JSON file: {e}[/red]")
            raise typer.Exit(code=1)

    if not code_snippets:
        console.print(
            "[red]No code snippets provided. Use --code, --file, or --json[/red]"
        )
        raise typer.Exit(code=1)

    # Generate run_id if not provided
    if run_id is None:
        run_id = generate_run_id("codelist")

    # Determine session management based on existing session
    init_session, cleanup_session, status_message = determine_session_management(
        task_id, run_id, keep_session, timeout
    )

    # Create a table to show the code snippets
    table = Table(title="Code Snippets to Execute")
    table.add_column("#", style="cyan", width=4)
    table.add_column("Preview", style="white")

    for i, snippet in enumerate(code_snippets):
        preview = snippet[:60].replace("\n", "\\n")
        if len(snippet) > 60:
            preview += "..."
        table.add_row(str(i + 1), preview)

    console.print(
        Panel(
            f"[bold blue]Code List Execution[/bold blue]\n\n"
            f"[cyan]Generator:[/cyan] CodeListGenerator\n"
            f"[cyan]Task ID:[/cyan] {task_id}\n"
            f"[cyan]Run ID:[/cyan] {run_id}\n"
            f"[cyan]Total snippets:[/cyan] {len(code_snippets)}\n"
            f"[cyan]Step prefix:[/cyan] {step_prefix}\n"
            f"[cyan]Session:[/cyan] {status_message}\n"
            f"[cyan]Keep session:[/cyan] {keep_session}",
            title="Execution Setup",
            border_style="blue",
        )
    )
    console.print(table)
    console.print()

    try:
        # Create code list generator
        generator = CodeListGenerator(
            code_snippets=code_snippets, step_prefix=step_prefix
        )

        # Execute code list with determined session management
        result = replay_with_generator(
            task_id=task_id,
            run_id=run_id,
            generator=generator,
            timeout=timeout,
            init_session=init_session,
            cleanup_session=cleanup_session,
        )

        if result:
            console.print(
                "\n[green]✅ Code list execution completed successfully![/green]"
            )
            console.print(f"[cyan]Run ID:[/cyan] {result}")
            if keep_session:
                console.print(
                    f"\n[yellow]Warning: Session {run_id} is still active[/yellow]"
                )
        else:
            console.print("\n[red]❌ Code list execution failed[/red]")
            raise typer.Exit(code=1)

    except KeyboardInterrupt:
        console.print("\n[yellow]Code list execution interrupted by user.[/yellow]")
        raise typer.Exit(code=130)
    except Exception as e:
        console.print(f"\n[red]Unexpected error: {e}[/red]")
        raise typer.Exit(code=1)


@run_app.command(
    "custom",
    epilog="""Examples:\n
  # Use custom generator with default args\n
  orch-replay run custom task_123 my_generator.py MyCustomGenerator\n
  \n
  # Use custom generator with args and specific run ID\n
  orch-replay run custom task_123 my_generator.py MyCustomGenerator --args '{"param1": "value1"}' --run-id my_run\n""",
)
def run_custom(
    task_id: Annotated[str, typer.Argument(help="Task ID for the sandbox")],
    generator_file: Annotated[
        Path, typer.Argument(help="Python file containing custom generator class")
    ],
    generator_class: Annotated[
        str, typer.Argument(help="Name of the generator class to instantiate")
    ],
    run_id: Annotated[
        Optional[str],
        typer.Option(
            "--run-id", help="Run ID for the sandbox (auto-generated if not provided)"
        ),
    ] = None,
    generator_args: Annotated[
        Optional[str],
        typer.Option(
            "--args", help="JSON string of arguments to pass to generator constructor"
        ),
    ] = None,
    timeout: Annotated[
        int, typer.Option("--timeout", "-t", help="HTTP timeout in seconds")
    ] = 300,
    keep_session: Annotated[
        bool, typer.Option("--keep-session", help="Keep session alive after execution")
    ] = False,
):
    """Execute using a custom generator class.

    This allows you to define your own generator in a Python file and use it
    via the CLI. The generator class must inherit from ExecutionGenerator.
    """
    if not generator_file.exists():
        console.print(f"[red]Error: Generator file not found: {generator_file}[/red]")
        raise typer.Exit(code=1)

    # Generate run_id if not provided
    if run_id is None:
        run_id = generate_run_id("custom")

    # Determine session management based on existing session
    init_session, cleanup_session, status_message = determine_session_management(
        task_id, run_id, keep_session, timeout
    )

    console.print(
        Panel(
            f"[bold blue]Custom Generator Execution[/bold blue]\n\n"
            f"[cyan]Task ID:[/cyan] {task_id}\n"
            f"[cyan]Run ID:[/cyan] {run_id}\n"
            f"[cyan]Generator file:[/cyan] {generator_file}\n"
            f"[cyan]Generator class:[/cyan] {generator_class}\n"
            f"[cyan]Arguments:[/cyan] {generator_args or 'None'}\n"
            f"[cyan]Session:[/cyan] {status_message}\n"
            f"[cyan]Keep session:[/cyan] {keep_session}",
            title="Loading Custom Generator",
            border_style="blue",
        )
    )

    try:
        # Import the generator module dynamically
        import importlib.util
        import sys

        spec = importlib.util.spec_from_file_location(
            "custom_generator", generator_file
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules["custom_generator"] = module
        spec.loader.exec_module(module)

        # Get the generator class
        if not hasattr(module, generator_class):
            console.print(
                f"[red]Generator class '{generator_class}' not found in {generator_file}[/red]"
            )
            raise typer.Exit(code=1)

        GeneratorClass = getattr(module, generator_class)

        # Parse constructor arguments
        args = {}
        if generator_args:
            try:
                args = json.loads(generator_args)
                if not isinstance(args, dict):
                    console.print("[red]Generator args must be a JSON object[/red]")
                    raise typer.Exit(code=1)
            except json.JSONDecodeError as e:
                console.print(f"[red]Invalid JSON in generator args: {e}[/red]")
                raise typer.Exit(code=1)

        # Instantiate generator
        try:
            generator = GeneratorClass(**args)
            console.print(f"[green]✅ Successfully loaded {generator_class}[/green]")
        except Exception as e:
            console.print(f"[red]Failed to instantiate generator: {e}[/red]")
            raise typer.Exit(code=1)

    except Exception as e:
        console.print(f"[red]Failed to load custom generator: {e}[/red]")
        raise typer.Exit(code=1)

    console.print()

    try:
        # Execute using custom generator with determined session management
        result = replay_with_generator(
            task_id=task_id,
            run_id=run_id,
            generator=generator,
            timeout=timeout,
            init_session=init_session,
            cleanup_session=cleanup_session,
        )

        if result:
            console.print(
                "\n[green]✅ Custom generator execution completed successfully![/green]"
            )
            console.print(f"[cyan]Run ID:[/cyan] {result}")
            if keep_session:
                console.print(
                    f"\n[yellow]Warning: Session {run_id} is still active[/yellow]"
                )
        else:
            console.print("\n[red]❌ Custom generator execution failed[/red]")
            raise typer.Exit(code=1)

    except KeyboardInterrupt:
        console.print(
            "\n[yellow]Custom generator execution interrupted by user.[/yellow]"
        )
        raise typer.Exit(code=130)
    except Exception as e:
        console.print(f"\n[red]Unexpected error: {e}[/red]")
        raise typer.Exit(code=1)


@run_app.command("verify")
def run_verify(
    task_id: Annotated[str, typer.Argument(help="Task ID")],
    run_id: Annotated[str, typer.Argument(help="Run ID")],
    wait_seconds: Annotated[
        int, typer.Option(help="Max seconds to wait for verification")
    ] = 100,
):
    """
    Verify a completed notebook run against golden output.

    This sends the output file to the verification API and waits for results.
    The run must have been completed and the output file must be in GCS.

    Example:
        # After running a notebook
        orch-replay run notebook my_task ./nb.ipynb --run-id my_run

        # Verify the results
        orch-replay run verify my_task my_run

        # With longer wait time
        orch-replay run verify my_task my_run --wait-seconds 200
    """
    from ..constants import GCS_RESULT_PREFIX

    session_id = run_id
    output_file = f"{GCS_RESULT_PREFIX}/{task_id}/{run_id}/output.xlsx"

    console.print(
        Panel(
            f"[bold blue]Verification Configuration[/bold blue]\n\n"
            f"[cyan]Task ID:[/cyan] {task_id}\n"
            f"[cyan]Run ID:[/cyan] {run_id}\n"
            f"[cyan]Session ID:[/cyan] {session_id}\n"
            f"[cyan]Output:[/cyan] {output_file}",
            title="Verification Setup",
            border_style="blue",
        )
    )
    console.print()

    try:
        verify_run(output_file, task_id, wait_result_seconds=wait_seconds)
        console.print("\n[green]Verification complete![/green]")

    except Exception as e:
        console.print(f"\n[red]Verification failed: {e}[/red]")
        raise typer.Exit(code=1)
