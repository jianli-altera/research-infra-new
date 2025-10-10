"""Notebook replay functionality.

This module provides functions for parsing and replaying Jupyter notebooks
cell by cell through a remote sandbox environment.
"""

import signal
import asyncio
import time
from pathlib import Path

import httpx

from tools.orchestrator_replay.constants import (
    SHORTCUT_VERIFY_BASE_URL,
    SHORTCUT_VERIFY_PATH,
)
from tools.orchestrator_replay.generators import (
    ExecutionContext,
    ExecutionGenerator,
    NotebookReplayGenerator,
)
from tools.orchestrator_replay.session import (
    cleanup_sandbox,
    execute_cell,
    init_sandbox,
)


def verify_run(output_file: str, task_id: str, wait_result_seconds: int = 100):
    """Verify a run by sending the output file to the verification API.

    Args:
        output_file: GCS path to the output file
        task_id: Task ID
        wait_result_seconds: Maximum time to wait for verification results
    """
    start_time = time.time()
    timeout_duration = wait_result_seconds
    base_wait_seconds = 5
    attempt = 0

    while time.time() - start_time < timeout_duration:
        attempt += 1
        with httpx.Client(timeout=200) as client:
            response = client.post(
                SHORTCUT_VERIFY_BASE_URL + SHORTCUT_VERIFY_PATH,
                json={
                    "output_file": output_file,
                    "task_id": task_id,
                },
            )
        if response.status_code != 200:
            print(f"❌ Failed to verify run: {response.text}")
            break
        if response.json().get("success"):
            break
        # maybe the files are not ready yet, so we need to wait and try again
        elapsed_time = time.time() - start_time
        remaining_time = timeout_duration - elapsed_time
        print(
            f"❌ Failed to verify run: {response.text}, attempt {attempt} (elapsed: {elapsed_time:.1f}s, remaining: {remaining_time:.1f}s)"
        )

        if remaining_time <= 0:
            break

        wait_seconds = min(remaining_time, base_wait_seconds)
        print(f"Waiting for {wait_seconds:.1f} seconds before next attempt")
        time.sleep(wait_seconds)

    response = response.json()
    print(f"verify_run response: {response}")
    return response

async def verify_run_async(output_file: str, task_id: str, wait_result_seconds: int = 100):
    """Verify a run by sending the output file to the verification API (async version).

    Args:
        output_file: GCS path to the output file
        task_id: Task ID
        wait_result_seconds: Maximum time to wait for verification results
    """
    start_time = time.time()
    timeout_duration = wait_result_seconds
    base_wait_seconds = 5
    attempt = 0

    while time.time() - start_time < timeout_duration:
        attempt += 1
        async with httpx.AsyncClient(timeout=200) as client:
            response = await client.post(
                SHORTCUT_VERIFY_BASE_URL + SHORTCUT_VERIFY_PATH,
                json={
                    "output_file": output_file,
                    "task_id": task_id,
                },
            )
        if response.status_code != 200:
            print(f"❌ Failed to verify run: {response.text}")
            break
        if response.json().get("success"):
            break
        # maybe the files are not ready yet, so we need to wait and try again
        elapsed_time = time.time() - start_time
        remaining_time = timeout_duration - elapsed_time
        print(
            f"❌ Failed to verify run: {response.text}, attempt {attempt} (elapsed: {elapsed_time:.1f}s, remaining: {remaining_time:.1f}s)"
        )

        if remaining_time <= 0:
            break

        wait_seconds = min(remaining_time, base_wait_seconds)
        print(f"Waiting for {wait_seconds:.1f} seconds before next attempt")
        await asyncio.sleep(wait_seconds)

    response = response.json()
    print(f"verify_run response: {response}")
    return response

def replay_with_generator(
    task_id: str,
    run_id: str,
    generator: ExecutionGenerator,
    timeout: int = 300,
    init_session: bool = True,
    cleanup_session: bool = True,
) -> str | None:
    """Execute code using a pluggable generator.

    This is the core execution function that works with any ExecutionGenerator.
    Users can inject their own generators to customize execution behavior.

    Args:
        task_id: Task ID
        run_id: Run ID for the sandbox
        generator: The execution generator to use
        timeout: HTTP timeout in seconds
        init_session: Whether to initialize a new session (default: True)
        cleanup_session: Whether to cleanup session after completion (default: True)

    Returns:
        run_id if successful, None otherwise

    Session Management:
        - init_session=True, cleanup_session=True: One-off execution (default)
        - init_session=False, cleanup_session=False: Use existing session
        - init_session=True, cleanup_session=False: Start session, keep it running
        - init_session=False, cleanup_session=True: Use existing, cleanup after
    """
    print(f"=== Executing with {generator.__class__.__name__} ===")
    print(f"Run ID: {run_id}\n")

    # Create execution context
    context = ExecutionContext(task_id=task_id, run_id=run_id)

    success = True
    terminated_early = False
    client_ref = {"client": None, "run_id": run_id, "task_id": task_id}

    def signal_handler(signum, frame):
        """Handle interrupt signals (Ctrl+C) by performing cleanup."""
        print(f"\n🛑 Received signal {signum}. Performing cleanup...")
        if client_ref["client"]:
            cleanup_sandbox(
                client_ref["client"], client_ref["run_id"], client_ref["task_id"]
            )
        print("💀 Exiting...")
        exit(1)

    # Set up signal handler for Ctrl+C
    original_sigint_handler = signal.signal(signal.SIGINT, signal_handler)

    with httpx.Client(timeout=timeout) as client:
        try:
            client_ref["client"] = client

            # Initialize sandbox if requested
            if init_session:
                print("🚀 Initializing sandbox...")
                init_result = init_sandbox(client, run_id, task_id)

                if not init_result["success"]:
                    print(f"❌ Failed to initialize sandbox: {init_result['error']}")
                    return None

                print(
                    f"✅ Sandbox initialized (session: {init_result['session_id']})\n"
                )
            else:
                print("📎 Using existing session (skipping initialization)\n")

            # Call generator's on_start hook
            try:
                generator.on_start(context)
            except Exception as e:
                print(f"❌ Generator initialization failed: {e}")
                return None

            # Create the generator and start execution
            step_generator = generator.generate_steps(context)
            current_step = None

            try:
                # Get first step
                current_step = next(step_generator)

                while current_step is not None:
                    print(f"⚡ Step {current_step.step_id}: Executing...")

                    # Show content preview
                    content_preview = current_step.content[:100].replace("\n", "\\n")
                    if len(current_step.content) > 100:
                        content_preview += "..."
                    print(f"   Content: {content_preview}")

                    # Execute step
                    result = execute_cell(client, run_id, task_id, current_step.content)

                    if not result["success"]:
                        print(
                            f"❌ Step {current_step.step_id} failed: {result['error']}"
                        )
                        success = False
                        # Still send result to generator so it can adapt

                    # Display results
                    if result.get("result"):
                        cell_result = result["result"]
                        if cell_result.get("stdout"):
                            print("📤 Output:")
                            for line in cell_result["stdout"].split("\n"):
                                if line.strip():
                                    print(f"   {line}")

                        if cell_result.get("stderr"):
                            print(f"⚠️  Stderr: {cell_result['stderr']}")

                        if cell_result.get("error"):
                            print(f"❌ Error: {cell_result['error']}")
                            success = False
                    else:
                        print(f"❌ No result: {result}")
                        success = False

                    # Check if generator wants to stop early
                    if generator.should_stop_early(context, result):
                        print("⏹️  Early termination requested by generator")
                        terminated_early = True
                        break

                    # Send result back to generator and get next step
                    try:
                        current_step = step_generator.send(result)
                    except StopIteration:
                        # Generator is done
                        current_step = None

                    print()  # Add spacing between steps

            except StopIteration:
                # Generator completed normally
                pass

            if terminated_early:
                print("⏹️  Execution terminated early")

        except KeyboardInterrupt:
            print("\n🛑 Keyboard interrupt received. Cleanup already performed.")
            success = False
        except Exception as e:
            print(f"\n❌ Unexpected error: {e}")
            success = False
        finally:
            # Call generator's on_finish hook
            try:
                generator.on_finish(context, success)
            except Exception as e:
                print(f"⚠️  Generator cleanup failed: {e}")

            # Cleanup sandbox if requested
            if cleanup_session:
                cleanup_sandbox(client, run_id, task_id)
            else:
                print("\n⚠️  Session kept alive (skipping cleanup)")

            # Restore original signal handler
            signal.signal(signal.SIGINT, original_sigint_handler)
            client_ref["client"] = None

    print("\n✅ Execution complete!" if success else "\n❌ Execution failed!")
    print(f"Executed {context.executed_steps} steps")

    return run_id if success else None


def replay_notebook(
    task_id: str,
    run_id: str,
    notebook_path: Path,
    start_cell: int = 0,
    end_cell: int | None = None,
    skip_markdown: bool = True,
    timeout: int = 300,
    init_session: bool = True,
    cleanup_session: bool = True,
    stop_on_end: bool = False,
) -> str | None:
    """Replay a Jupyter notebook cell by cell.

    This function is now a convenience wrapper around replay_with_generator
    that uses the NotebookReplayGenerator.

    Args:
        task_id: Task ID
        run_id: Run ID for the sandbox
        notebook_path: Path to the .ipynb file
        start_cell: Starting cell index (0-based)
        end_cell: Ending cell index (inclusive, None for all cells)
        skip_markdown: Whether to skip markdown cells
        timeout: HTTP timeout in seconds
        init_session: Whether to initialize a new session (default: True)
        cleanup_session: Whether to cleanup session after completion (default: True)
        stop_on_end: Whether to stop when encountering 'should_continue: end'

    Returns:
        run_id if successful, None otherwise

    Session Management:
        - init_session=True, cleanup_session=True: One-off replay (default)
        - init_session=False, cleanup_session=False: Use existing session
        - init_session=True, cleanup_session=False: Start session, keep it running
        - init_session=False, cleanup_session=True: Use existing, cleanup after
    """
    # Create a notebook replay generator with the specified parameters
    generator = NotebookReplayGenerator(
        notebook_path=notebook_path,
        start_cell=start_cell,
        end_cell=end_cell,
        skip_markdown=skip_markdown,
        stop_on_end=stop_on_end,
    )

    # Use the generic execution function
    return replay_with_generator(
        task_id=task_id,
        run_id=run_id,
        generator=generator,
        timeout=timeout,
        init_session=init_session,
        cleanup_session=cleanup_session,
    )
