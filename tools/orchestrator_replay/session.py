"""Session management for orchestrator replay.

This module provides functions for initializing and managing remote sandbox sessions.

A session is uniquely identified by the combination of task_id and run_id,
which together form a session_id: {task_id}_{run_id}
"""

from typing import Any, Dict

import httpx

from .constants import ORCHESTRATOR_ENV_BASE_URL


def get_session_id(task_id: str, run_id: str) -> str:
    """Generate a session ID from task_id and run_id.

    Args:
        task_id: Task identifier
        run_id: Run identifier

    Returns:
        Session ID in the format: {task_id}_{run_id}
    """
    return run_id
    # NOTE:
    return f"{task_id}_{run_id}"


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

    Returns:
        Dictionary with initialization results containing:
        - success (bool): Whether initialization succeeded
        - result (dict): Response data from the API
        - error (str|None): Error message if failed
        - session_id (str): Session ID (task_id_run_id)
    """
    session_id = get_session_id(task_id, run_id)

    try:
        response = client.post(
            f"{ORCHESTRATOR_ENV_BASE_URL}-init-sandbox.modal.run",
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
                "session_id": session_id,
            }

        result = response.json()
        return {
            "success": result.get("success", False),
            "result": result,
            "error": None
            if result.get("success")
            else result.get("error", "Unknown error"),
            "session_id": session_id,
        }

    except Exception as e:
        return {
            "success": False,
            "error": f"Request failed: {e}",
            "result": None,
            "session_id": session_id,
        }


def get_sandbox_status(
    client: httpx.Client,
    run_id: str,
    task_id: str,
) -> Dict[str, Any]:
    """Get the status of a sandbox session.

    Args:
        client: HTTP client session
        run_id: Run ID
        task_id: Task ID

    Returns:
        Dictionary with session status containing:
        - exists (bool): Whether the session exists
        - is_setup (bool): Whether the session is set up
        - cells_executed (int): Number of cells executed
        - instance_id (str): Task ID
        - run_id (str): Run ID
        - notebook_id (str): Notebook ID
        - session_id (str): Session ID (task_id_run_id)
    """
    session_id = get_session_id(task_id, run_id)

    try:
        response = client.get(
            f"{ORCHESTRATOR_ENV_BASE_URL}-sandbox-status.modal.run",
            params={
                "instance_id": task_id,
                "run_id": run_id,
                "notebook_id": "main",
            },
        )

        if response.status_code != 200:
            return {
                "exists": False,
                "error": f"HTTP {response.status_code}: {response.text}",
                "session_id": session_id,
            }

        data = response.json()
        data["session_id"] = session_id
        return data

    except Exception as e:
        return {
            "exists": False,
            "error": f"Request failed: {e}",
            "session_id": session_id,
        }


def cleanup_sandbox(
    client: httpx.Client,
    run_id: str,
    task_id: str,
) -> str | None:
    """Clean up sandbox resources.

    Args:
        client: HTTP client session
        run_id: Run ID
        task_id: Task ID

    Returns:
        Output file path if cleanup was successful, None otherwise
    """
    session_id = get_session_id(task_id, run_id)
    print(f"\n🧹 Cleaning up sandbox (session: {session_id})...")
    output_file = None

    try:
        response = client.post(
            f"{ORCHESTRATOR_ENV_BASE_URL}-terminate-sandbox.modal.run",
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

    return output_file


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
        Dictionary with execution results containing:
        - success (bool): Whether execution succeeded
        - result (dict): Response data from the API (if success)
        - error (str): Error message (if failed)
    """
    try:
        response = client.post(
            f"{ORCHESTRATOR_ENV_BASE_URL}-execute-cell.modal.run",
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
