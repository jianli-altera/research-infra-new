#!/usr/bin/env python3
"""
Kernel Manager for persistent Python execution in Modal sandboxes.
Runs inside the sandbox and provides HTTP API for notebook execution.
Uses real Jupyter kernels for proper isolation and feature support.
"""

import asyncio
import base64
import logging
import os
import queue
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import cloudpickle as cp
import nbformat as nbf
import uvicorn
from fastapi import FastAPI, HTTPException
from jupyter_client import KernelManager
from jupyter_client.blocking import BlockingKernelClient
from pydantic import BaseModel

# ===== Configuration =====

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Directories for state persistence
SANDBOX_WORKSPACE = os.environ.get("SANDBOX_WORKSPACE", "/workspace")
STATE_DIR = Path(SANDBOX_WORKSPACE) / "notebooks_state"
NB_DIR = Path(SANDBOX_WORKSPACE) / "notebooks"
STATE_DIR.mkdir(exist_ok=True, parents=True)
NB_DIR.mkdir(exist_ok=True, parents=True)

# Kernel configuration constants
KERNEL_STARTUP_TIMEOUT = 10
KERNEL_EXECUTION_TIMEOUT = 600
CHECKPOINT_TIMEOUT = 30
GIT_TIMEOUT = 5

# Special markers for state serialization
CHECKPOINT_START_MARKER = "CHECKPOINT_START"
CHECKPOINT_END_MARKER = "CHECKPOINT_END"

# Globals to filter out when saving state
FILTERED_GLOBALS = {"In", "Out", "get_ipython", "exit", "quit"}

# ===== API Models =====


class CreateNotebookRequest(BaseModel):
    notebook_id: str


class ExecuteRequest(BaseModel):
    notebook_id: str
    code: str


class ExecuteResponse(BaseModel):
    success: bool
    stdout: str
    stderr: str
    error: Optional[str]
    cell_index: int
    execution_count: int
    git_changes: Optional[List[str]]
    terminated: bool = False


class FirstCellRequest(BaseModel):
    notebook_id: str
    task_prompt: str
    write_prompt_file: bool = True
    full_prompt: Optional[str] = None
    first_cell_code: Optional[str] = None


# ===== Helper Functions =====


def get_git_changes() -> Optional[List[str]]:
    """Get list of changed files in git repository."""
    try:
        work_dir = SANDBOX_WORKSPACE
        result = subprocess.run(
            ["git", "-C", str(work_dir), "diff", "--name-only"],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT,
        )
        if result.returncode == 0:
            return [f for f in result.stdout.strip().split("\n") if f]
    except Exception:
        pass
    return None


# ===== Main NotebookKernel Class =====


class NotebookKernel:
    """Manages a single notebook's Jupyter kernel and state."""

    def __init__(self, notebook_id: str, nb_path: str, ckpt_path: str):
        self.notebook_id = notebook_id
        self.nb_path = Path(nb_path)
        self.ckpt_path = Path(ckpt_path)
        self.nb = self._load_or_create_notebook()
        self.terminated = False
        self.kernel_manager: Optional[KernelManager] = None
        self.kernel_client: Optional[BlockingKernelClient] = None
        self._kernel_started = False
        self._lock = asyncio.Lock()  # Lock for serializing executions

        # Start kernel
        self._start_kernel()

        # Restore checkpoint if it exists
        self._restore_checkpoint_if_exists()

    def _load_or_create_notebook(self) -> nbf.NotebookNode:
        """Load existing notebook or create new one."""
        if self.nb_path.exists():
            with open(self.nb_path) as f:
                return nbf.read(f, as_version=4)
        return nbf.v4.new_notebook()

    def _restore_checkpoint_if_exists(self):
        """Restore checkpoint if it exists."""
        if self.ckpt_path.exists():
            try:
                with open(self.ckpt_path, "rb") as f:
                    saved_locals = cp.load(f)
                self._restore_state(saved_locals)
                logger.info(f"Restored state for notebook {self.notebook_id}")
            except Exception as e:
                logger.error(
                    f"Failed to restore state for notebook {self.notebook_id}: {e}"
                )

    def _start_kernel(self):
        """Start a new Jupyter kernel"""
        if self._kernel_started:
            logger.debug(f"Kernel already started for notebook {self.notebook_id}")
            return

        logger.info(f"Starting new kernel for notebook {self.notebook_id}...")

        # Create kernel manager with PYTHONPATH set to include agent libs
        self.kernel_manager = KernelManager(kernel_name="python3")

        # Set environment to include agent libs in Python path
        env = os.environ.copy()
        # Agent libs are at {SANDBOX_WORKSPACE}/srv/agent_libs
        agent_libs_path = os.path.join(SANDBOX_WORKSPACE, "srv", "agent_libs")
        env["PYTHONPATH"] = f"{agent_libs_path}:" + env.get("PYTHONPATH", "")

        logger.info(f"Setting PYTHONPATH to include: {agent_libs_path}")
        self.kernel_manager.start_kernel(cwd=SANDBOX_WORKSPACE, env=env)

        # Create kernel client
        self.kernel_client = self.kernel_manager.blocking_client()
        self.kernel_client.start_channels()

        # Wait for kernel to be ready
        self.kernel_client.wait_for_ready(timeout=KERNEL_STARTUP_TIMEOUT)

        self._kernel_started = True
        logger.info(f"Kernel started successfully for notebook {self.notebook_id}")

    def _restore_state(self, saved_locals: Dict[str, Any]):
        """Restore saved state to kernel"""
        # Encode state with cloudpickle and restore in kernel
        serialized = cp.dumps(saved_locals)
        encoded = base64.b64encode(serialized).decode("utf-8")

        restore_code = f"""
import cloudpickle as cp
import base64

encoded_state = '''{encoded}'''
decoded = base64.b64decode(encoded_state)
saved_locals = cp.loads(decoded)

# Restore variables to current namespace
for k, v in saved_locals.items():
    globals()[k] = v

print(f"Restored {{len(saved_locals)}} variables")
"""
        # Execute restoration code
        self._execute_code_sync(restore_code)

    def _execute_code_sync(
        self,
        code: str,
        timeout: int = KERNEL_EXECUTION_TIMEOUT,
    ) -> Dict[str, Any]:
        """Execute code in the kernel and return results (synchronous version)"""
        if not self._kernel_started:
            self._start_kernel()

        # Send code to kernel
        preview = code if len(code) <= 300 else code[:300] + "... [truncated]"
        logger.info(
            f"[{self.notebook_id}] Starting execution (timeout={timeout}s). Code preview:\n{preview}"
        )
        msg_id = self.kernel_client.execute(code)

        # Collect outputs
        stdout_outputs = []
        stderr_outputs = []
        error_outputs = []
        execute_result_outputs = []

        # Process messages from kernel
        start_time = time.time()

        while True:
            try:
                # Check timeout
                if time.time() - start_time > timeout:
                    logger.error(
                        f"[{self.notebook_id}] Execution timed out after {timeout} seconds"
                    )
                    return {
                        "stdout": "\n".join(stdout_outputs),
                        "stderr": f"Execution timed out after {timeout} seconds",
                        "success": False,
                    }

                # Get message with short timeout
                try:
                    msg = self.kernel_client.get_iopub_msg(timeout=1)
                except queue.Empty:
                    continue

                msg_type = msg["msg_type"]
                content = msg["content"]

                # Check if this message is for our execution
                if msg["parent_header"].get("msg_id") != msg_id:
                    continue

                # Handle different message types
                if msg_type == "stream":
                    if content["name"] == "stdout":
                        text_val = content.get("text") or ""
                        stdout_outputs.append(text_val)
                        logger.info(f"[{self.notebook_id}] stdout: {text_val.rstrip()}")
                    elif content["name"] == "stderr":
                        text_val = content.get("text") or ""
                        stderr_outputs.append(text_val)
                        logger.info(f"[{self.notebook_id}] stderr: {text_val.rstrip()}")

                elif msg_type == "error":
                    error_name = content.get("ename", "Error")
                    error_value = content.get("evalue", "Unknown error")
                    error_outputs.append(f"{error_name}: {error_value}")
                    if "traceback" in content:
                        error_outputs.extend(content["traceback"])
                    logger.error(
                        f"[{self.notebook_id}] error: {error_name}: {error_value}"
                    )
                    tb = content.get("traceback", [])
                    for line in tb:
                        logger.error(f"[{self.notebook_id}] traceback: {line}")

                elif msg_type == "execute_result":
                    data = content.get("data", {})
                    if "text/plain" in data:
                        execute_result_outputs.append(data["text/plain"])
                    keys = ", ".join(sorted(list(data.keys())))
                    logger.info(f"[{self.notebook_id}] execute_result keys: {keys}")

                elif msg_type == "status" and content["execution_state"] == "idle":
                    # Execution complete
                    logger.debug(
                        f"[{self.notebook_id}] status=idle (execution complete)"
                    )
                    break

            except Exception as e:
                logger.error(f"Error processing kernel message: {e}")
                return {
                    "stdout": "\n".join(stdout_outputs),
                    "stderr": f"Error processing kernel message: {e}",
                    "success": False,
                }

        # Combine outputs
        all_stderr = stderr_outputs + error_outputs
        all_stdout = stdout_outputs + execute_result_outputs
        success = len(error_outputs) == 0

        logger.info(
            f"[{self.notebook_id}] Execution finished. success={success}, stdout_len={len('\n'.join(all_stdout))}, stderr_len={len('\n'.join(all_stderr))}"
        )

        return {
            "stdout": "\n".join(all_stdout).strip(),
            "stderr": "\n".join(all_stderr).strip(),
            "success": success,
        }

    async def execute(self, code: str) -> Dict[str, Any]:
        """Execute code in this notebook's kernel."""
        if self.terminated:
            return {
                "success": False,
                "stdout": "",
                "stderr": "",
                "error": "Notebook has been terminated",
                "cell_index": len(self.nb.cells),
                "execution_count": 0,
                "git_changes": None,
                "terminated": True,
            }

        # Use lock to serialize executions for this notebook
        async with self._lock:
            # Check for termination signal in code
            if "%%TERMINATE%%" in code:
                self.terminated = True
                self.shutdown_kernel()

            # Execute code in kernel
            try:
                result = await asyncio.get_event_loop().run_in_executor(
                    None, self._execute_code_sync, code
                )
            except Exception as e:
                result = {
                    "success": False,
                    "stdout": "",
                    "stderr": str(e),
                }

            success = result["success"]
            stdout_text = result["stdout"]
            stderr_text = result["stderr"]
            error_msg = result["stderr"] if not success else None

            # Create notebook cell
            cell = nbf.v4.new_code_cell(source=code)
            outputs = []

            if stdout_text:
                outputs.append(
                    nbf.v4.new_output("stream", name="stdout", text=stdout_text)
                )
            if stderr_text and success:
                outputs.append(
                    nbf.v4.new_output("stream", name="stderr", text=stderr_text)
                )
            if not success and error_msg:
                # Parse error for better formatting
                error_lines = error_msg.split("\n")
                if error_lines:
                    error_type = "ExecutionError"
                    if ": " in error_lines[0]:
                        error_type, _ = error_lines[0].split(": ", 1)
                    outputs.append(
                        nbf.v4.new_output(
                            "error",
                            ename=error_type,
                            evalue=error_msg,
                            traceback=error_lines,
                        )
                    )

            cell.outputs = outputs
            cell.execution_count = (
                sum(1 for c in self.nb.cells if c.cell_type == "code") + 1
            )
            self.nb.cells.append(cell)

            # Save notebook
            with open(self.nb_path, "w") as f:
                nbf.write(self.nb, f)

            # Save checkpoint (only if successful to avoid corrupting state)
            if success:
                await self._save_checkpoint()

            # Get git changes
            git_changes = get_git_changes()

            return {
                "success": success,
                "stdout": stdout_text,
                "stderr": stderr_text,
                "error": error_msg,
                "cell_index": len(self.nb.cells) - 1,
                "execution_count": cell.execution_count,
                "git_changes": git_changes,
                "terminated": self.terminated,
            }

    async def _save_checkpoint(self):
        """Save current kernel state to checkpoint"""
        try:
            # Get current globals from kernel
            get_globals_code = f"""
import cloudpickle as cp
import base64

# Get all current globals
current_globals = globals().copy()

# Filter out non-picklable objects
picklable_globals = {{}}
for name, value in current_globals.items():
    if not name.startswith('_') and name not in  {{"In", "Out", "get_ipython", "exit", "quit"}}:
        try:
            cp.dumps(value)
            picklable_globals[name] = value
        except Exception:
            pass

# Serialize and encode
serialized = cp.dumps(picklable_globals)
encoded = base64.b64encode(serialized).decode('utf-8')
print(f"{CHECKPOINT_START_MARKER}{{encoded}}{CHECKPOINT_END_MARKER}")
"""
            result = await asyncio.get_event_loop().run_in_executor(
                None,
                self._execute_code_sync,
                get_globals_code,
                CHECKPOINT_TIMEOUT,
            )

            if result["success"] and CHECKPOINT_START_MARKER in result["stdout"]:
                stdout = result["stdout"]
                start_idx = stdout.find(CHECKPOINT_START_MARKER) + len(
                    CHECKPOINT_START_MARKER
                )
                end_idx = stdout.find(CHECKPOINT_END_MARKER)

                if end_idx > start_idx:
                    encoded_data = stdout[start_idx:end_idx]
                    decoded_data = base64.b64decode(encoded_data)

                    with open(self.ckpt_path, "wb") as f:
                        f.write(decoded_data)

                    logger.debug(f"Saved checkpoint for notebook {self.notebook_id}")
        except Exception as e:
            logger.error(f"Failed to save checkpoint: {e}")

    def shutdown_kernel(self):
        """Shutdown the kernel"""
        if self._kernel_started and self.kernel_client:
            logger.info(f"Shutting down kernel for notebook {self.notebook_id}")
            try:
                self.kernel_client.stop_channels()
                self.kernel_manager.shutdown_kernel()
                self._kernel_started = False
                logger.info(
                    f"Kernel shut down successfully for notebook {self.notebook_id}"
                )
            except Exception as e:
                logger.error(f"Error shutting down kernel: {e}")

        self.kernel_manager = None
        self.kernel_client = None

    def restart_kernel(self):
        """Restart the kernel"""
        logger.info(f"Restarting kernel for notebook {self.notebook_id}")
        self.shutdown_kernel()
        self._start_kernel()


# ===== Global State =====

kernels: Dict[str, NotebookKernel] = {}


# ===== FastAPI Application =====

app = FastAPI(title="Notebook Kernel Manager")


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy", "kernels": len(kernels)}


@app.post("/create")
async def create_notebook(req: CreateNotebookRequest):
    """Create or ensure a notebook kernel exists."""
    if req.notebook_id in kernels:
        return {"status": "exists", "notebook_id": req.notebook_id}

    nb_path = str(NB_DIR / f"{req.notebook_id}.ipynb")
    ckpt_path = str(STATE_DIR / f"{req.notebook_id}.pkl")

    kernels[req.notebook_id] = NotebookKernel(req.notebook_id, nb_path, ckpt_path)

    # Create empty notebook file if it doesn't exist
    if not Path(nb_path).exists():
        with open(nb_path, "w") as f:
            nbf.write(kernels[req.notebook_id].nb, f)

    return {"status": "created", "notebook_id": req.notebook_id}


@app.post("/exec", response_model=ExecuteResponse)
async def execute_cell(req: ExecuteRequest):
    """Execute code in a notebook kernel."""
    # Auto-create kernel if it doesn't exist
    if req.notebook_id not in kernels:
        await create_notebook(CreateNotebookRequest(notebook_id=req.notebook_id))

    kernel = kernels[req.notebook_id]
    result = await kernel.execute(req.code)

    return ExecuteResponse(**result)


@app.get("/notebooks")
async def list_notebooks():
    """List all active notebooks."""
    return {
        "notebooks": [
            {"id": nid, "terminated": kernel.terminated, "cells": len(kernel.nb.cells)}
            for nid, kernel in kernels.items()
        ]
    }


@app.get("/notebook/{notebook_id}")
async def get_notebook_info(notebook_id: str):
    """Get information about a specific notebook."""
    if notebook_id not in kernels:
        raise HTTPException(status_code=404, detail="Notebook not found")

    kernel = kernels[notebook_id]
    return {
        "notebook_id": notebook_id,
        "terminated": kernel.terminated,
        "cells": len(kernel.nb.cells),
        "execution_count": sum(1 for c in kernel.nb.cells if c.cell_type == "code"),
    }


@app.post("/restart/{notebook_id}")
async def restart_notebook_kernel(notebook_id: str):
    """Restart the kernel for a specific notebook."""
    if notebook_id not in kernels:
        raise HTTPException(status_code=404, detail="Notebook not found")

    kernel = kernels[notebook_id]
    kernel.restart_kernel()

    return {"status": "restarted", "notebook_id": notebook_id}


@app.post("/shutdown/{notebook_id}")
async def shutdown_notebook_kernel(notebook_id: str):
    """Shutdown the kernel for a specific notebook."""
    if notebook_id not in kernels:
        raise HTTPException(status_code=404, detail="Notebook not found")

    kernel = kernels[notebook_id]
    kernel.shutdown_kernel()

    # Remove from registry
    del kernels[notebook_id]

    return {"status": "shutdown", "notebook_id": notebook_id}


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup all kernels on shutdown"""
    logger.info("Shutting down all kernels...")
    for notebook_id, kernel in list(kernels.items()):
        try:
            kernel.shutdown_kernel()
        except Exception as e:
            logger.error(f"Error shutting down kernel {notebook_id}: {e}")
    kernels.clear()


if __name__ == "__main__":
    # Run the server
    uvicorn.run(app, host="0.0.0.0", port=8899, log_level="info")
