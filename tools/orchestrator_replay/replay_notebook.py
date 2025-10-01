#!/usr/bin/env python3
"""
Replay a Jupyter notebook cell by cell by sending each cell to the service endpoint.
Similar to test_import.py but for full notebooks.
"""

import json
import signal
import time
from pathlib import Path
from typing import Any, Dict, List, TypedDict

import httpx
from google.cloud import storage

from rl_env.envs.utils.download_notebook import download_notebook

BASE_URL = "https://fairies-training2--test-app"

# GCS Configuration
GCS_BUCKET = "shortcut_bg_task"
GCP_PROJECT_ID = "Shortcut-Infra"  # Replace with your actual GCP project ID

# GCS path prefixes
GCS_TASK_PREFIX = "benchmarks/ten_tests"
GCS_RESULT_PREFIX = "rlenv/test"

# Verification API configuration
SHORTCUT_VERIFY_BASE_URL = (
    "https://shortcut-staging--shortcut-runner-benchmark-api.modal.run"
)
SHORTCUT_VERIFY_PATH = "/learning/verify"


class ReplayState(TypedDict):
    client: httpx.Client | None
    run_id: str | None
    task_id: str | None


# Global replay state
_replay_state: ReplayState = {
    "client": None,
    "run_id": None,
    "task_id": None,
}


def cleanup_sandbox(
    client: httpx.Client | None = None,
    run_id: str | None = None,
    task_id: str | None = None,
) -> str | None:
    """Clean up sandbox resources.

    Args:
        client: HTTP client session (uses global replay state if None)
        run_id: Run ID (uses global replay state if None)
        task_id: Task ID (uses global replay state if None)

    Returns:
        Output file if cleanup was successful, None otherwise
    """
    global _replay_state

    # Use provided parameters or fall back to global replay state
    if client is None:
        client = _replay_state["client"]
    if run_id is None:
        run_id = _replay_state["run_id"]
    if task_id is None:
        task_id = _replay_state["task_id"]

    if client is None or run_id is None or task_id is None:
        print("⚠️  Cannot cleanup: missing client, run_id, or task_id")
        return None

    print("\n🧹 Cleaning up sandbox...")
    output_file = None

    try:
        response = client.post(
            f"{BASE_URL}-terminate-sandbox.modal.run",
            json={
                "instance_id": task_id,
                "run_id": run_id,
                "notebook_id": "main",
            },
        )
        if response.status_code != 200:
            print(f"⚠️  Failed to terminate sandbox: {response.text}")
        elif response.json().get("success"):
            print("✅ Sandbox terminated")
            output_file = response.json().get("output_file")
        else:
            print(f"⚠️  Termination result: {response.json()}")

    except Exception as e:
        print(f"⚠️  Failed to terminate sandbox: {e}")
    finally:
        _replay_state["client"] = None
        _replay_state["run_id"] = None
        _replay_state["task_id"] = None

    return output_file


def _signal_handler(signum, frame):
    """Handle interrupt signals (Ctrl+C) by performing cleanup."""
    print(f"\n🛑 Received signal {signum}. Performing cleanup...")
    cleanup_sandbox()
    print("💀 Exiting...")
    exit(1)


def download_run_files(run_id: str, task_id: str, root: Path):
    """Download run files from GCS to local directory."""
    storage_client = storage.Client(project=GCP_PROJECT_ID)
    bucket = storage_client.bucket(GCS_BUCKET)

    # Create run directory structure
    runs_dir = root / "runs"
    runs_dir.mkdir(exist_ok=True)

    run_dir = runs_dir / run_id
    run_dir.mkdir(exist_ok=True)

    # Download input files
    blob = bucket.blob(f"{GCS_TASK_PREFIX}/{task_id}/Initial.xlsx")
    blob.download_to_filename(run_dir / "Initial.xlsx")

    blob = bucket.blob(f"{GCS_TASK_PREFIX}/{task_id}/golden_Final.xlsx")
    blob.download_to_filename(run_dir / "golden_Final.xlsx")

    # Download output file (wait for it to be available)
    blob = bucket.blob(f"{GCS_RESULT_PREFIX}/{task_id}/{run_id}/output.xlsx")

    # Wait up to 5 minutes for output file to be available
    for i in range(300):
        if blob.exists():
            break
        time.sleep(1)

    blob.download_to_filename(run_dir / "output.xlsx")


def verify_run(output_file: str, task_id: str, wait_result_seconds: int = 100):
    """Verify a run by sending the output file to the verification API."""
    import time

    start_time = time.time()
    timeout_duration = wait_result_seconds  # wait_result_seconds seconds total timeout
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


def init_sandbox(
    client: httpx.Client,
    run_id: str,
    task_id: str,
) -> Dict[str, Any]:
    """Initialize a sandbox environment.

    Args:
        client: HTTP client session
        run_id: The run ID for the sandbox
        task_id: The task ID for the sandbox
        timeout: HTTP timeout in seconds

    Returns:
        Dictionary with initialization results
    """
    try:
        response = client.post(
            f"{BASE_URL}-init-sandbox.modal.run",
            json={
                "instance_id": task_id,
                "run_id": run_id,
                "notebook_id": "main",
                "model_endpoint": "test",
            },
        )

        if response.status_code != 200:
            return {
                "success": False,
                "error": f"HTTP {response.status_code}: {response.text}",
            }

        result = response.json()
        return {
            "success": result.get("success", False),
            "result": result,
            "error": None
            if result.get("success")
            else result.get("error", "Unknown error"),
        }

    except Exception as e:
        return {"success": False, "error": f"Request failed: {e}", "result": None}


def execute_cell(
    client: httpx.Client,
    run_id: str,
    task_id: str,
    cell_content: str,
) -> Dict[str, Any]:
    """Execute a single cell via the service endpoint.

    Args:
        client: HTTP client session
        run_id: The run ID for the sandbox
        task_id: The task ID for the sandbox
        cell_content: The cell content to execute

    Returns:
        Dictionary with execution results
    """
    try:
        response = client.post(
            f"{BASE_URL}-execute-cell.modal.run",
            json={
                "instance_id": task_id,
                "run_id": run_id,
                "notebook_id": "main",
                "cell_content": cell_content,
            },
        )

        if response.status_code != 200:
            return {
                "success": False,
                "error": f"HTTP {response.status_code}: {response.text}",
            }

        result = response.json()
        return {"success": True, "result": result}

    except Exception as e:
        return {"success": False, "error": f"Request failed: {e}"}


def replay_notebook(
    task_id: str,
    instance_id: str,
    notebook_path: Path | None = None,
    run_id: str | None = None,
    start_cell: int = 0,
    end_cell: int | None = None,
    skip_markdown: bool = True,
    timeout: int = 300,
    verify: bool = False,
) -> str | None:
    """Replay a Jupyter notebook cell by cell.

    Args:
        task_id: Task ID
        instance_id: Instance ID
        notebook_path: Path to the .ipynb file (will be downloaded if not provided)
        run_id: Optional run ID (will generate if not provided)
        start_cell: Starting cell index (0-based)
        end_cell: Ending cell index (inclusive, None for all cells)
        skip_markdown: Whether to skip markdown cells
        timeout: HTTP timeout in seconds
        verify: Whether to verify the run after completion

    Returns:
        run_id if successful, None otherwise
    """
    global _replay_state

    if run_id is None:
        run_id = f"replay_{task_id}_{int(time.time())}"

    if notebook_path is None:
        notebook_path = Path(
            download_notebook(task_id=task_id, run_id=instance_id) + "/main.ipynb"
        )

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

    # Set up signal handler for Ctrl+C
    original_sigint_handler = signal.signal(signal.SIGINT, _signal_handler)
    with httpx.Client(timeout=timeout) as client:
        try:
            # Store replay state for signal handler
            _replay_state["client"] = client
            _replay_state["run_id"] = run_id
            _replay_state["task_id"] = task_id

            # Initialize sandbox
            print("🚀 Initializing sandbox...")
            init_result = init_sandbox(client, run_id, task_id)

            if not init_result["success"]:
                print(f"❌ Failed to initialize sandbox: {init_result['error']}")
                return None

            print("✅ Sandbox initialized\n")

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

                if cell_result.get("stderr"):
                    print(f"⚠️  Stderr: {cell_result['stderr']}")

                if cell_result.get("error"):
                    print(f"❌ Error: {cell_result['error']}")
                    success = False

                executed_count += 1
                print()  # Add spacing between cells

        except KeyboardInterrupt:
            # This should be handled by the signal handler, but just in case
            print("\n🛑 Keyboard interrupt received. Cleanup already performed.")
            success = False
        except Exception as e:
            print(f"\n❌ Unexpected error: {e}")
            success = False
        finally:
            # Always cleanup sandbox before exiting
            output_file = cleanup_sandbox()

            # Restore original signal handler
            signal.signal(signal.SIGINT, original_sigint_handler)

            # Clear replay state
            _replay_state["client"] = None
            _replay_state["run_id"] = None
            _replay_state["task_id"] = None

    print(
        "\n✅ Notebook replay complete!"
        if success
        else "\n❌ Notebook replay complete!"
    )
    print(f"Executed {executed_count} cells")

    if verify and output_file:
        # NOTE: this output file is actually not the file that endpoint accepts
        # e.g.
        # output file: /data/rlenv/test/62ce1abd_13bd_4589_8abb_186b67881718/replay_62ce1abd_13bd_4589_8abb_186b67881718_1759216397/output.xlsx
        # correct file: don't have /data/ part
        print(f"Verifying run with output file {output_file}")
        # verify_run(output_file, task_id)
        verify_run(f"{GCS_RESULT_PREFIX}/{task_id}/{run_id}/output.xlsx", task_id)

    return run_id if success else None


if __name__ == "__main__":
    verify_run(
        f"{GCS_RESULT_PREFIX}/62ce1abd_13bd_4589_8abb_186b67881718/replay_62ce1abd_13bd_4589_8abb_186b67881718_1759214447/output.xlsx",
        "62ce1abd_13bd_4589_8abb_186b67881718",
    )
