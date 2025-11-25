"""Task runner for benchmark tasks with verification."""

import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from shortcut_sdk.config import WorkbookClientConfig
from shortcut_sdk.operations import run_agent_with_file
from shortcut_sdk.utils import download_file, fetch_task_config, verify_result


class TaskConfig(BaseModel):
    """Task configuration from benchmark API."""

    task_id: str
    query: str
    benchmark_file_url: str


class TaskResult(BaseModel):
    """Result from running a single task."""

    task_id: str
    success: bool
    verified: bool | None = None
    score: float | None = None
    session_id: str | None = None
    query_id: str | None = None
    duration_ms: int | None = None
    output_file: str | None = None
    error: str | None = None


def fetch_task(benchmark_api_url: str, task_id: str, api_key: str | None = None) -> TaskConfig:
    """
    Fetch task configuration from benchmark API.

    Args:
        benchmark_api_url: Base URL for benchmark API
        task_id: Task ID to fetch
        api_key: Optional API key for authentication

    Returns:
        TaskConfig with task details

    Raises:
        requests.RequestException: If request fails
        ValueError: If response is invalid

    Example:
        >>> task = fetch_task("http://localhost:8000", "type_1")
        >>> print(task.query)
    """
    task_dict = fetch_task_config(benchmark_api_url, task_id, api_key)
    return TaskConfig(
        task_id=task_dict["id"],
        query=task_dict["query"],
        benchmark_file_url=task_dict["benchmarkFileUrl"],
    )


def run_task(
    client_config: WorkbookClientConfig,
    benchmark_api_url: str,
    task_id: str,
    verification_api_url: str | None = None,
    timeout: int = 300,
    save_output: bool = False,
    output_dir: str | None = None,
    verbose: bool = False,
    api_key: str | None = None,
) -> TaskResult:
    """
    Run a complete benchmark task: fetch config, download file, run query, verify.

    This is composition in action:
    1. Fetch task config from benchmark API
    2. Download benchmark file
    3. Run agent with file (uses run_agent_with_file)
    4. Verify result if verification API provided
    5. Optionally save output and metadata

    Args:
        client_config: WorkbookClientConfig for creating clients
        benchmark_api_url: URL of the benchmark API
        task_id: Task ID to run
        verification_api_url: Optional verification API URL
        timeout: Maximum time for query completion in seconds
        save_output: Whether to save output file and metadata
        output_dir: Directory to save output (required if save_output=True)
        verbose: Whether to print status updates
        api_key: Optional API key for authentication

    Returns:
        TaskResult with execution details

    Example:
        >>> config = WorkbookClientConfig(base_url="http://localhost:3000/api")
        >>> result = run_task(
        ...     client_config=config,
        ...     benchmark_api_url="http://localhost:8000",
        ...     task_id="type_1",
        ...     verification_api_url="http://localhost:8000",
        ...     save_output=True,
        ...     output_dir="./results"
        ... )
        >>> print(f"Verified: {result.verified}, Score: {result.score}")
    """
    benchmark_file_path: str | None = None
    output_file_path: str | None = None
    saved_output_path: str | None = None

    try:
        if verbose:
            print(f"[{task_id}] Fetching task configuration...")

        # 1. Fetch task config
        task = fetch_task(benchmark_api_url, task_id, api_key)

        if verbose:
            print(f"[{task_id}] Query: {task.query}")
            print(f"[{task_id}] Downloading benchmark file...")

        # 2. Download benchmark file
        benchmark_file_path = download_file(task.benchmark_file_url, api_key=api_key)

        # 3. Create temp output file
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            output_file_path = tmp.name

        if verbose:
            print(f"[{task_id}] Running agent query...")

        # 4. Run agent with file (COMPOSITION!)
        run_result = run_agent_with_file(
            client_config=client_config,
            input_file=benchmark_file_path,
            query=task.query,
            output_file=output_file_path,
            timeout=timeout,
            verbose=verbose,
        )

        if verbose:
            duration_s = run_result["durationMs"] / 1000
            print(f"[{task_id}] Query completed in {duration_s:.1f}s")

        # 5. Verify if API provided
        verified = None
        score = None
        if verification_api_url:
            if verbose:
                print(f"[{task_id}] Verifying result...")

            verify_res = verify_result(verification_api_url, task_id, output_file_path)
            verified = verify_res.get("success", False)
            score = verify_res.get("score")

            if verbose:
                status = "✓ verified" if verified else "✗ not verified"
                score_text = f", score: {score:.2f}" if score is not None else ""
                print(f"[{task_id}] {status}{score_text}")

        # 6. Save output if requested
        if save_output and output_dir:
            os.makedirs(output_dir, exist_ok=True)

            # Create unique subdirectory for this run
            timestamp = datetime.now().isoformat().replace(":", "-").replace(".", "-")
            task_dir = os.path.join(output_dir, f"{task_id}_{timestamp}")
            os.makedirs(task_dir, exist_ok=True)

            # Copy files
            saved_input_path = os.path.join(task_dir, f"input_{Path(benchmark_file_path).name}")
            shutil.copy2(benchmark_file_path, saved_input_path)

            saved_output_path = os.path.join(task_dir, "output.xlsx")
            shutil.copy2(output_file_path, saved_output_path)

            # Save metadata
            metadata = {
                "taskId": task_id,
                "query": task.query,
                "sessionId": run_result["sessionId"],
                "queryId": run_result["queryId"],
                "verified": verified,
                "score": score,
                "durationMs": run_result["durationMs"],
                "timestamp": datetime.now().isoformat(),
            }
            metadata_path = os.path.join(task_dir, "metadata.json")
            with open(metadata_path, "w") as f:
                json.dump(metadata, f, indent=2)

            if verbose:
                print(f"[{task_id}] Saved to: {task_dir}")

        return TaskResult(
            task_id=task_id,
            success=True,
            verified=verified,
            score=score,
            session_id=run_result["sessionId"],
            query_id=run_result["queryId"],
            duration_ms=run_result["durationMs"],
            output_file=saved_output_path,
        )

    except Exception as e:
        error_message = str(e)
        if verbose:
            print(f"[{task_id}] ✗ Failed: {error_message}")

        return TaskResult(
            task_id=task_id,
            success=False,
            error=error_message,
        )

    finally:
        # Cleanup temp files
        if benchmark_file_path and os.path.exists(benchmark_file_path):
            os.unlink(benchmark_file_path)
        if output_file_path and os.path.exists(output_file_path):
            os.unlink(output_file_path)
