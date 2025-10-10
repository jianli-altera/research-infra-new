#!/usr/bin/env python3
"""
Incremental LeaderAgent execution using Modal sandboxes
Uses kernel_manager.py for true persistent Python interpreter state.
"""

import asyncio
from datetime import datetime
from typing import Any, Dict

import httpx
import modal

from rl_env.envs.orchestrator_env.config import (
    APP_NAME,
    DEFAULT_WORK_DIR,
    KERNEL_MANAGER_PORT,
    SANDBOX_CPU,
    SANDBOX_IDLE_TIMEOUT,
    SANDBOX_MEMORY,
    SANDBOX_TIMEOUT,
)
from rl_env.envs.orchestrator_env.helpers import (
    create_error_response,
    create_success_response,
    get_sandbox_key,
    wait_for_kernel_manager_health,
)
from rl_env.envs.orchestrator_env.modal_image import (
    build_app_image,
    build_sandbox_image,
)
from rl_env.envs.orchestrator_env.modal_volume import longcut_py_volume, sandbox_volume
from rl_env.envs.orchestrator_env.models import (
    CellExecutionRequest,
    CellExecutionResponse,
    SandboxInitRequest,
    SandboxStatusResponse,
    SandboxTerminateRequest,
)

# ============================================================================
# Modal Setup
# ============================================================================

app = modal.App(APP_NAME)

# Build base image using shared helper
image = build_app_image()

# Persistent storage for sandbox IDs
sandbox_registry = modal.Dict.from_name(
    "orchestrator-sandbox-registry", create_if_missing=True
)

# ============================================================================
# API Endpoints
# ============================================================================


# NOTE: this is a hack to parse the first cell input and output from the stdout because research needed it.
def parse_first_cell(stdout: str) -> tuple[str, str]:
    """Parse the first cell input and output from the stdout"""
    import re

    # Use DOTALL flag to make . match newlines, and use non-greedy matching
    first_cell_code_match = re.search(
        r"<first_cell_code>(.*?)</first_cell_code>", stdout, re.DOTALL
    )
    first_cell_output_match = re.search(
        r"<first_cell_output>(.*?)</first_cell_output>", stdout, re.DOTALL
    )

    if not first_cell_code_match or not first_cell_output_match:
        raise ValueError(
            "Could not find first_cell_code or first_cell_output in stdout"
        )

    first_cell_code = first_cell_code_match.group(1).strip()
    first_cell_output = first_cell_output_match.group(1).strip()

    return first_cell_code, first_cell_output


async def parse_first_cell_async(stdout: str) -> tuple[str, str]:
    return await asyncio.to_thread(parse_first_cell, stdout)


# NOTE: part of the 600-sec timeout is the sandbox setup timeout, which needs to create a connection to the spreadsheet environment
@app.function(
    image=image,
    timeout=600,
    volumes={
        "/mnt/vol": sandbox_volume,
    },
)
@modal.fastapi_endpoint(method="POST")
async def init_sandbox(request: SandboxInitRequest) -> Dict[str, Any]:
    """Initialize a new sandbox for an instance"""
    import pprint

    print(f"[INIT] request: {pprint.pformat(request)}")

    sandbox_key = get_sandbox_key(request.instance_id, request.run_id)
    # NOTE: this is a hack, because research side is using it for now
    if request.instance_id:
        request.task_id = request.instance_id

    # Check if already exists in registry
    existing_sandbox = await sandbox_registry.get.aio(sandbox_key)
    if existing_sandbox:
        return {
            "status": "exists",
            "message": f"Sandbox {sandbox_key} already exists",
            "sandbox_id": existing_sandbox["sandbox_id"],
            "created_at": existing_sandbox["created_at"],
        }
    else:
        print(f"[INIT] Sandbox {sandbox_key} does not exist, creating new one")

    # Create Modal sandbox with encrypted port for kernel manager
    try:
        sandbox_workspace = f"/sandbox_files/{request.instance_id}/{request.run_id}"
        # Create image with environment variable
        sandbox_image = build_sandbox_image(
            additional_env_vars={
                "RUN_ID": str(request.run_id),
                "TASK_ID": str(request.task_id),
                "SANDBOX_WORKSPACE": sandbox_workspace,
                # this is implied from the volume mount above and the build_longcut_volume.py script
                "PYTHONPATH": "/libs/latest/",
            }
        )

        # Use custom CPU count if specified, otherwise use default
        cpu_count = request.num_cpus if request.num_cpus is not None else SANDBOX_CPU
        print(f"[INIT] Creating sandbox with {cpu_count} CPUs")

        sandbox = await modal.Sandbox.create.aio(
            "python",
            "/scripts/kernel_manager.py",
            image=sandbox_image,
            app=app,
            secrets=[modal.Secret.from_name("gcp-model-garden-secret")],
            encrypted_ports=[KERNEL_MANAGER_PORT],
            timeout=SANDBOX_TIMEOUT,
            idle_timeout=SANDBOX_IDLE_TIMEOUT,
            memory=SANDBOX_MEMORY,
            cpu=cpu_count,
            volumes={
                "/sandbox_files": sandbox_volume,
                "/libs": longcut_py_volume,
            },
        )

        # Setup environment
        print("[INIT] Setting up sandbox environment")
        setup_success = await wait_for_kernel_manager_health(sandbox)
        if not setup_success:
            await sandbox.terminate.aio()
            return create_error_response("Failed to setup sandbox environment")

        # Get RPC URL from tunnel
        print("[INIT] Getting RPC URL from tunnel")
        rpc_url = (await sandbox.tunnels.aio())[KERNEL_MANAGER_PORT].url
        print(f"[INIT] RPC URL: {rpc_url}")

        # Create notebook via kernel manager
        async with httpx.AsyncClient(timeout=100) as client:
            try:
                response = await client.post(
                    f"{rpc_url}/create", json={"notebook_id": request.notebook_id}
                )
                if response.status_code != 200:
                    # sandbox.terminate()
                    return create_error_response(
                        f"Failed to create notebook: {response.text}"
                    )
            except Exception as e:
                # sandbox.terminate()
                return create_error_response(
                    f"Failed to connect to kernel manager: {str(e)}"
                )

        from importlib.resources import files

        first_cell_code = (
            files("rl_env.envs.orchestrator_env")
            .joinpath("scaffolding_import.py")
            .read_text(encoding="utf-8")
        )

        async with httpx.AsyncClient(timeout=200) as client:
            response = await client.post(
                f"{rpc_url}/exec",
                json={
                    "notebook_id": request.notebook_id,
                    "code": first_cell_code,
                },
            )
            if response.status_code != 200:
                print(
                    f"[INIT] Warning: failed to initialize first cell: {response.text}"
                )
            else:
                print(
                    f"[INIT] Successfully initialized first cell with {len(first_cell_code)} chars"
                )
                print(f"[INIT] first cell code: {response.json()}")

        data = response.json()
        stdout = data.get("stdout", "")
        first_cell_code, first_cell_output = await parse_first_cell_async(stdout)
        # print(f"[INIT] first cell code: {first_cell_code}")
        # print(f"[INIT] first cell output: {first_cell_output}")

        # Store sandbox info in registry
        sandbox_info = {
            "sandbox_id": sandbox.object_id,
            "rpc_url": rpc_url,
            "instance_id": request.instance_id,
            "run_id": request.run_id,
            "notebook_id": request.notebook_id,
            "created_at": datetime.now().isoformat(),
            "model_endpoint": request.model_endpoint,
            "task_id": request.task_id,
        }
        await sandbox_registry.put.aio(sandbox_key, sandbox_info)

        return create_success_response(
            f"Sandbox {sandbox_key} created successfully",
            sandbox_id=sandbox.object_id,
            rpc_url=rpc_url,
            instance_id=request.instance_id,
            first_cell_code=first_cell_code,
            first_cell_output=first_cell_output,
        )

    except Exception as e:
        return create_error_response(str(e))


@app.function(image=image, timeout=300)
@modal.fastapi_endpoint(method="POST")
async def execute_cell(request: CellExecutionRequest) -> CellExecutionResponse:
    """Execute a single cell via the kernel manager"""
    sandbox_key = get_sandbox_key(request.instance_id, request.run_id)

    # Retrieve sandbox info from registry
    sandbox_info = await sandbox_registry.get.aio(sandbox_key)
    if not sandbox_info:
        return CellExecutionResponse(
            success=False,
            cell_index=-1,
            error=f"Sandbox {sandbox_key} not found. Please initialize first.",
        )

    try:
        # Execute via kernel manager RPC
        async with httpx.AsyncClient(timeout=120) as client:
            payload = {"notebook_id": request.notebook_id, "code": request.cell_content}
            print(
                f"[EXEC] Execute cell request: {payload} to {sandbox_info['rpc_url']}/exec"
            )
            response = await client.post(
                f"{sandbox_info['rpc_url']}/exec",
                json=payload,
            )
            print(f"[EXEC] Execute cell response: {response.text}")

            if response.status_code != 200:
                return CellExecutionResponse(
                    success=False,
                    cell_index=-1,
                    error=f"Kernel manager error: {response.text}",
                )

            data = response.json()

        return CellExecutionResponse(
            success=data["success"],
            cell_index=data["cell_index"],
            stdout=data.get("stdout", ""),
            stderr=data.get("stderr", ""),
            error=data.get("error"),
            terminated=data.get("terminated", False),
            git_changes=data.get("git_changes"),
        )

    except Exception as e:
        return CellExecutionResponse(success=False, cell_index=-1, error=str(e))


@app.function(image=image)
@modal.fastapi_endpoint(method="GET")
async def sandbox_status(
    instance_id: str, run_id: str, notebook_id: str = "main"
) -> SandboxStatusResponse:
    """Get status of a sandbox"""
    sandbox_key = get_sandbox_key(instance_id, run_id)

    # Check in registry
    sandbox_info = await sandbox_registry.get.aio(sandbox_key)
    if not sandbox_info:
        return SandboxStatusResponse(
            exists=False,
            is_setup=False,
            cells_executed=0,
            instance_id=instance_id,
            run_id=run_id,
            notebook_id=notebook_id,
        )

    try:
        # Get notebook info via kernel manager
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{sandbox_info['rpc_url']}/notebook/{notebook_id}"
            )

            if response.status_code == 200:
                data = response.json()
                return SandboxStatusResponse(
                    exists=True,
                    is_setup=True,
                    cells_executed=data.get("execution_count", 0),
                    instance_id=instance_id,
                    run_id=run_id,
                    notebook_id=notebook_id,
                )
            else:
                # Notebook not found in kernel manager
                return SandboxStatusResponse(
                    exists=True,
                    is_setup=True,
                    cells_executed=0,
                    instance_id=instance_id,
                    run_id=run_id,
                    notebook_id=notebook_id,
                )
    except:
        # Sandbox might be terminated or kernel manager down
        return SandboxStatusResponse(
            exists=False,
            is_setup=False,
            cells_executed=0,
            instance_id=instance_id,
            run_id=run_id,
            notebook_id=notebook_id,
        )


@app.function(image=image)
@modal.fastapi_endpoint(method="POST")
async def get_solution_patch(request: SandboxTerminateRequest) -> Dict[str, Any]:
    """Get the solution patch from a sandbox without terminating it"""
    sandbox_key = get_sandbox_key(request.instance_id, request.run_id)

    # Get sandbox info from registry
    sandbox_info = await sandbox_registry.get.aio(sandbox_key)
    if not sandbox_info:
        return create_error_response(f"Sandbox {sandbox_key} not found")

    try:
        # Retrieve sandbox - handle case where sandbox might have been terminated
        try:
            sandbox = await modal.Sandbox.from_id.aio(sandbox_info["sandbox_id"])
        except Exception as sandbox_lookup_error:
            # Sandbox not found - likely terminated or timed out
            error_msg = str(sandbox_lookup_error)
            print(
                f"[ERROR] Sandbox {sandbox_info['sandbox_id']} lookup failed: {error_msg}"
            )

            # Clean up the registry entry since sandbox is gone
            try:
                await sandbox_registry.pop.aio(sandbox_key)
                print(
                    f"[CLEANUP] Removed stale sandbox entry {sandbox_key} from registry"
                )
            except Exception as e:
                print(
                    f"[CLEANUP] Error removing stale sandbox entry {sandbox_key} from registry: {e}"
                )

            return create_error_response(
                f"Sandbox {sandbox_key} no longer exists (likely terminated or timed out): {error_msg}"
            )

        # Verify sandbox is still alive before proceeding
        try:
            # Quick health check - try to execute a simple command
            health_proc = await sandbox.exec.aio("echo", "health_check")
            await health_proc.wait(timeout=5)  # 5 second timeout for health check
            if health_proc.returncode != 0:
                raise Exception("Sandbox health check failed")
        except Exception as health_error:
            print(
                f"[ERROR] Sandbox {sandbox_info['sandbox_id']} health check failed: {health_error}"
            )

            # Clean up registry entry
            try:
                await sandbox_registry.pop.aio(sandbox_key)
                print(
                    f"[CLEANUP] Removed unhealthy sandbox entry {sandbox_key} from registry"
                )
            except Exception as e:
                print(
                    f"[CLEANUP] Error removing unhealthy sandbox entry {sandbox_key} from registry: {e}"
                )

            return create_error_response(
                f"Sandbox {sandbox_key} is not responsive: {health_error}"
            )

        # Stage all changes and get the diff
        # Note: We use 'git add -A' to stage all changes (new, modified, deleted files)
        # Then 'git diff --staged' to get the diff of staged changes
        proc = await sandbox.exec.aio(
            "bash", "-c", f"cd {DEFAULT_WORK_DIR} && git add -A"
        )
        await proc.wait()

        if proc.returncode != 0:
            stderr = await proc.stderr.read.aio() if proc.stderr else ""
            return create_error_response(f"Failed to stage changes: {stderr}")

        # Get the staged diff
        # --no-color: Don't use ANSI color codes
        # --no-ext-diff: Don't use external diff tools
        proc = await sandbox.exec.aio(
            "bash",
            "-c",
            f"cd {DEFAULT_WORK_DIR} && git diff --staged --no-color --no-ext-diff",
        )
        await proc.wait()

        if proc.returncode != 0:
            stderr = await proc.stderr.read.aio() if proc.stderr else ""
            return create_error_response(f"Failed to get diff: {stderr}")

        patch = await proc.stdout.read.aio() if proc.stdout else ""

        # Get notebook execution count for metadata
        cells_executed = 0
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(
                    f"{sandbox_info['rpc_url']}/notebook/{request.notebook_id}"
                )
                if response.status_code == 200:
                    notebook_info = response.json()
                    cells_executed = notebook_info.get("execution_count", 0)
        except Exception as e:
            print(f"Failed to get notebook info: {e}")

        # Create metadata
        metadata = {
            "instance_id": request.instance_id,
            "run_id": request.run_id,
            "notebook_id": request.notebook_id,
            "cells_executed": cells_executed,
            "patch_length": len(patch),
            "has_changes": bool(patch.strip()),
            "timestamp": datetime.now().isoformat(),
        }

        return create_success_response(
            "Solution patch retrieved successfully", patch=patch, metadata=metadata
        )

    except Exception as e:
        return create_error_response(f"Error retrieving solution patch: {str(e)}")


@app.function(image=image)
@modal.fastapi_endpoint(method="GET")
async def cleanup_stale_sandboxes() -> Dict[str, Any]:
    """Clean up stale sandbox registry entries where sandboxes no longer exist"""
    cleanup_count = 0
    total_entries = await sandbox_registry.len.aio()
    stale_keys = []

    print(f"[CLEANUP] Starting cleanup of {total_entries} registry entries")

    async for sandbox_key, sandbox_info in sandbox_registry.items.aio():
        try:
            # Try to retrieve the sandbox
            sandbox = await modal.Sandbox.from_id.aio(sandbox_info["sandbox_id"])

            # Quick health check
            health_proc = await sandbox.exec.aio("echo", "health")
            await health_proc.wait()
            if health_proc.returncode != 0:
                stale_keys.append(sandbox_key)
                print(f"[CLEANUP] Found unhealthy sandbox: {sandbox_key}")

        except Exception as e:
            # Sandbox not found or not responsive
            stale_keys.append(sandbox_key)
            print(f"[CLEANUP] Found stale sandbox: {sandbox_key} - {str(e)[:100]}")

    # Remove stale entries
    for key in stale_keys:
        try:
            await sandbox_registry.pop.aio(key)
            cleanup_count += 1
        except Exception as e:
            print(
                f"[CLEANUP] Error removing stale sandbox entry {key} from registry: {e}"
            )

    return create_success_response(
        f"Cleanup completed: removed {cleanup_count} stale entries out of {total_entries} total",
        cleanup_count=cleanup_count,
        total_entries=total_entries,
        remaining_entries=await sandbox_registry.len.aio(),
    )


@app.function(image=image)
@modal.fastapi_endpoint(method="POST")
async def terminate_sandbox(request: SandboxTerminateRequest) -> Dict[str, Any]:
    """Terminate a sandbox and cleanup resources.

    This endpoint only handles termination. Use get_solution_patch to retrieve
    the solution before terminating.
    """
    sandbox_key = get_sandbox_key(request.instance_id, request.run_id)

    # Get sandbox info from registry
    sandbox_info = await sandbox_registry.get.aio(sandbox_key)
    if not sandbox_info:
        return create_error_response(f"Sandbox {sandbox_key} not found")

    from rl_env.envs.spreadsheet_env import SpreadsheetEnv

    spreadsheet_env = SpreadsheetEnv(
        task_id=sandbox_info["task_id"], session_id=sandbox_info["run_id"]
    )
    response = await spreadsheet_env.teardown()
    if not response or response.content.get("status") != "SUCCESS":
        return create_error_response(
            f"Failed to teardown spreadsheet environment: {response}"
        )
    output_file = response.content.get("detail")

    try:
        # Retrieve sandbox - handle case where sandbox might already be terminated
        try:
            sandbox = await modal.Sandbox.from_id.aio(sandbox_info["sandbox_id"])
        except Exception as sandbox_lookup_error:
            # Sandbox not found - likely already terminated or timed out
            error_msg = str(sandbox_lookup_error)
            print(
                f"[TERMINATE] Sandbox {sandbox_info['sandbox_id']} lookup failed: {error_msg}"
            )

            # Clean up the registry entry since sandbox is gone anyway
            try:
                await sandbox_registry.pop.aio(sandbox_key)
                print(
                    f"[TERMINATE] Removed stale sandbox entry {sandbox_key} from registry"
                )
            except Exception as e:
                print(
                    f"[TERMINATE] Error removing stale sandbox entry {sandbox_key} from registry: {e}"
                )

            # This is actually success - the sandbox is gone which is what we wanted
            return create_success_response(
                f"Sandbox {sandbox_key} was already terminated or timed out",
                instance_id=request.instance_id,
                run_id=request.run_id,
                notebook_id=request.notebook_id,
                terminated_at=datetime.now().isoformat(),
                note="Sandbox was already gone, cleaned up registry entry",
            )

        # Terminate sandbox
        try:
            await sandbox.terminate.aio()
        except Exception as terminate_error:
            print(
                f"[TERMINATE] Error terminating sandbox {sandbox_info['sandbox_id']}: {terminate_error}"
            )
            # Continue with cleanup even if termination failed

        # Remove from registry
        try:
            await sandbox_registry.pop.aio(sandbox_key)
        except Exception as e:
            print(
                f"[TERMINATE] Error removing sandbox entry {sandbox_key} from registry: {e}"
            )

        return create_success_response(
            f"Sandbox {sandbox_key} terminated successfully",
            instance_id=request.instance_id,
            run_id=request.run_id,
            notebook_id=request.notebook_id,
            terminated_at=datetime.now().isoformat(),
            output_file=output_file,
        )

    except Exception as e:
        return create_error_response(f"Error terminating sandbox: {str(e)}")
