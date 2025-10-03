"""Notebook replay functionality.

This module provides functions for parsing and replaying Jupyter notebooks
cell by cell through a remote sandbox environment.
"""

import json
import signal
import asyncio
import time
from pathlib import Path
from typing import Any, Dict, List

import httpx

from tools.orchestrator_replay.constants import (
    SHORTCUT_VERIFY_BASE_URL,
    SHORTCUT_VERIFY_PATH,
)
from tools.orchestrator_replay.session import (
    cleanup_sandbox,
    execute_cell,
    init_sandbox,
)


def parse_notebook(notebook_path: Path) -> List[Dict[str, Any]]:
    """Parse a Jupyter notebook and extract cells.

    Args:
        notebook_path: Path to the .ipynb file

    Returns:
        List of cell dictionaries with content and metadata
    """
    try:
        with open(notebook_path, encoding="utf-8") as f:
            notebook_data = json.load(f)
    except Exception as e:
        print(f"❌ Failed to read notebook {notebook_path}: {e}")
        return []

    cells = notebook_data.get("cells", [])
    parsed_cells = []

    for i, cell in enumerate(cells):
        cell_type = cell.get("cell_type", "code")
        source = cell.get("source", [])

        # Join source lines into a single string with proper line breaks
        if isinstance(source, list):
            content = "\n".join(source)
        else:
            content = source

        parsed_cells.append(
            {
                "index": i,
                "cell_type": cell_type,
                "content": content,
                "metadata": cell.get("metadata", {}),
                "execution_count": cell.get("execution_count"),
            }
        )

    return parsed_cells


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

    Returns:
        run_id if successful, None otherwise

    Session Management:
        - init_session=True, cleanup_session=True: One-off replay (default)
        - init_session=False, cleanup_session=False: Use existing session
        - init_session=True, cleanup_session=False: Start session, keep it running
        - init_session=False, cleanup_session=True: Use existing, cleanup after
    """
    print(f"=== Replaying Notebook: {notebook_path} ===")
    print(f"Run ID: {run_id}\n")

    # Parse notebook
    print("📖 Parsing notebook...")
    cells = parse_notebook(notebook_path)
    if not cells:
        print("❌ No cells found in notebook")
        return None

    print(f"Found {len(cells)} cells")

    # Determine cell range
    if end_cell is None:
        end_cell = len(cells) - 1
    else:
        end_cell = min(end_cell, len(cells) - 1)
    start_cell = max(start_cell, 0)
    end_cell = max(start_cell, end_cell)

    print(f"Will execute cells {start_cell} to {end_cell}")

    if skip_markdown:
        print("Skipping markdown cells\n")

    success = True
    executed_count = 0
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

            # Execute cells
            for i in range(start_cell, end_cell + 1):
                cell = cells[i]
                cell_type = cell["cell_type"]
                content = cell["content"].strip()

                if not content:
                    print(f"📝 Cell {i}: Empty cell, skipping")
                    continue

                if skip_markdown and cell_type == "markdown":
                    print(f"📝 Cell {i}: Markdown cell, skipping")
                    continue

                print(f"⚡ Cell {i} ({cell_type}): Executing...")

                # Show first few lines of cell content for context
                content_preview = content[:100].replace("\n", "\\n")
                if len(content) > 100:
                    content_preview += "..."
                print(f"   Content: {content_preview}")

                # Execute cell
                result = execute_cell(client, run_id, task_id, content)

                if not result["success"]:
                    print(f"❌ Cell {i} failed: {result['error']}")
                    success = False
                    continue

                # Display results
                cell_result = result["result"]
                if cell_result.get("stdout"):
                    print("📤 Output:")
                    for line in cell_result["stdout"].split("\n"):
                        if line.strip():
                            print(f"   {line}")

                    if stop_on_end and "should_continue: end" in cell_result["stdout"].lower():
                        print("🔚 Detected should_continue: end; stopping early by request")
                        terminated_early = True
                        break

                if cell_result.get("stderr"):
                    print(f"⚠️  Stderr: {cell_result['stderr']}")

                if cell_result.get("error"):
                    print(f"❌ Error: {cell_result['error']}")
                    success = False

                executed_count += 1
                print()  # Add spacing between cells

            if terminated_early:
                print("⏹️  Early termination requested; skipping remaining cells")

        except KeyboardInterrupt:
            print("\n🛑 Keyboard interrupt received. Cleanup already performed.")
            success = False
        except Exception as e:
            print(f"\n❌ Unexpected error: {e}")
            success = False
        finally:
            # Cleanup sandbox if requested
            if cleanup_session:
                cleanup_sandbox(client, run_id, task_id)
            else:
                print("\n⚠️  Session kept alive (skipping cleanup)")

            # Restore original signal handler
            signal.signal(signal.SIGINT, original_sigint_handler)
            client_ref["client"] = None

    print(
        "\n✅ Notebook replay complete!" if success else "\n❌ Notebook replay failed!"
    )
    print(f"Executed {executed_count} cells")

    return run_id if success else None
