import asyncio
import base64
import logging
import os
import pathlib
import time
import uuid
from pathlib import Path
from typing import Any

import cloudpickle
import httpx
import modal

# from agent_runtime.modal.interpreter_server import DEFAULT_PORT
# from fundamental.agent_runtime.base import AgentRuntime

logger = logging.getLogger(__name__)
DEFAULT_PORT = 8000
DEFAULT_WORKING_DIR = "/workspace"
DEFAULT_IDLE_TIMEOUT = 5 * 60  # 5 minutes


async def wait_for_interpreter_server(sandbox: modal.Sandbox, timeout: int = 30):
    server_url = (await sandbox.tunnels.aio())[DEFAULT_PORT].url
    start_time = time.time()
    while True:
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                init_resp = await client.get(f"{server_url}/health")
                print("health status:", init_resp.status_code, "body:", init_resp.text)
                break
        except Exception as e:
            print("error:", e)
            if time.time() - start_time > timeout:
                break
            await asyncio.sleep(1)


class ModalNewRuntime():
    def __init__(self, sandbox: modal.Sandbox, working_dir: str = DEFAULT_WORKING_DIR):
        super().__init__()
        self.sandbox = sandbox
        self._working_dir = working_dir
        self.interpreter = None

    @property
    def id(self) -> str:
        return self.sandbox.object_id

    @property
    def working_dir(self) -> str:
        return self._working_dir

    @staticmethod
    def from_id(sandbox_id: str, working_dir: str = DEFAULT_WORKING_DIR) -> "ModalNewRuntime":
        sandbox = modal.Sandbox.from_id(sandbox_id)
        return ModalNewRuntime(sandbox, working_dir=working_dir)

    @staticmethod
    async def create(
        image: modal.Image,
        *,
        timeout: int = 3600,
        volumes: dict[str | os.PathLike, modal.Volume | modal.CloudBucketMount] | None = None,
        working_dir: str = DEFAULT_WORKING_DIR,
        app_name: str = "CloudRuntime",
        sandbox_name: str | None = None,
    ) -> "ModalNewRuntime":
        app = await modal.App.lookup.aio(app_name, create_if_missing=True)
        # NOTE: this is to have the main/root process in the sandbox to be the interpreter
        # while keep the ability to run other commands in the sandbox
        image = image.add_local_file(Path(__file__).parent / "interpreter_server.py", remote_path="/app/interpreter_server.py").add_local_python_source(
            "fundamental", "tool_providers", "registry", "environments"
        )
        sandbox_name = sandbox_name or app_name + "-anonymous-" + str(uuid.uuid4())
        logger.info(f"Creating ModalNewRuntime with sandbox_name={sandbox_name}")
        try:
            sandbox = await modal.Sandbox.create.aio(
                "python",
                "/app/interpreter_server.py",
                app=app,
                image=image,
                timeout=timeout,
                idle_timeout=DEFAULT_IDLE_TIMEOUT,
                volumes=volumes or {},
                # network_file_systems=nfs or {}, # TODO: add nfs support
                block_network=False,
                workdir=working_dir,
                encrypted_ports=[DEFAULT_PORT],
                name=sandbox_name,
            )
        except modal.exception.AlreadyExistsError:
            logger.info(f"ModalNewRuntime already exists with sandbox_name={sandbox_name}, retrieving it")
            sandbox = await modal.Sandbox.from_name.aio(app_name=app_name, name=sandbox_name)
        except Exception as e:
            logger.error(f"Failed to create ModalNewRuntime: {e}")
            raise
        logger.info(f"ModalNewRuntime created successfully for sandbox={sandbox.object_id}, working_dir={working_dir}")
        await wait_for_interpreter_server(sandbox)
        return ModalNewRuntime(sandbox, working_dir=working_dir)

    def normalize_path(self, logical_path: str) -> str:
        # Normalize the path: if absolute, use as-is; otherwise prepend working_dir
        if pathlib.Path(logical_path).is_absolute():
            return logical_path
        else:
            return str(pathlib.Path(self.working_dir) / logical_path)

    async def save_file(self, logical_path: str, content: bytes) -> str:
        file_path = self.normalize_path(logical_path)
        async with await self.sandbox.open.aio(file_path, "wb") as f:
            await f.write.aio(content)
        return file_path

    async def read_file(self, logical_path: str) -> bytes:
        file_path = self.normalize_path(logical_path)

        async with await self.sandbox.open.aio(file_path, "rb") as f:
            return await f.read.aio()

    async def exists(self, logical_path: str) -> bool:
        """Check if a file exists at the logical path within the Modal workspace."""
        # Convert both Unix and Windows separators to forward slashes
        file_path = self.normalize_path(logical_path)

        p = await self.sandbox.exec.aio("test", "-f", file_path)
        await p.wait.aio()
        return p.returncode == 0

    async def delete(self, logical_path: str) -> bool:
        file_path = self.normalize_path(logical_path)

        p = await self.sandbox.exec.aio("rm", "-f", file_path)
        await p.wait.aio()
        return p.returncode == 0

    async def list_workspace_files(self, path: str = "/workspace") -> list[str]:
        """List all files in the workspace directory.

        Args:
            path: Directory path to list files from (default is /workspace)

        Returns:
            List of file paths in the workspace
        """
        try:
            # Use find command to list all files recursively
            p = await self.sandbox.exec.aio("find", path, "-type", "f", "-not", "-path", r"*/\.*")
            stdout = await p.stdout.read.aio()
            stderr = await p.stderr.read.aio()

            # Wait for the process to complete before accessing returncode
            await p.wait.aio()

            if p.returncode != 0:
                logger.error(f"Failed to list workspace files: {stderr}")
                return []

            # Parse the output to get file paths (decode bytes to string first)
            stdout_str = stdout.decode("utf-8") if isinstance(stdout, bytes) else stdout
            files = [line.strip() for line in stdout_str.splitlines() if line.strip()]
            return files
        except Exception as e:
            logger.error(f"Error listing workspace files: {e}")
            return []

    async def start_interpreter(self, globals: dict[str, Any] | None = None) -> str:
        """Initialize global variables in the interpreter.
        Note: the interpreter is not started here, it is started when the sandbox is created.
        """
        print(f"starting interpreter with globals: {globals}")
        server_url = (await self.sandbox.tunnels.aio())[DEFAULT_PORT].url
        async with httpx.AsyncClient(timeout=30.0) as client:
            init_resp = await client.post(
                f"{server_url}/init", json={"command": {"globals": base64.b64encode(cloudpickle.dumps(globals or {})).decode("utf-8")}}
            )
            print("init status:", init_resp.status_code, "body:", init_resp.text)

        return init_resp.json()["status"]

    async def _run_interpreter_code_impl(self, interpreter_id: str, code: str, timeout: float = -1) -> tuple[str, str]:
        # NOTE: we don't need the interpreter id for modal runtime
        server_url = (await self.sandbox.tunnels.aio())[DEFAULT_PORT].url
        async with httpx.AsyncClient(timeout=30.0) as client:
            exec_resp = await client.post(f"{server_url}/exec", json={"code": code, "timeout": timeout})
        if exec_resp.status_code != 200:
            return "", f"Error running interpreter code: {exec_resp.text}"
        exception = exec_resp.json().get("exception", "")
        if exception:
            return "", exception
        return exec_resp.json()["stdout"], exec_resp.json()["stderr"]

    async def _run_python_code_impl(self, code: str, variables: dict[str, Any] | None = None, output_file_path: str | None = None) -> tuple[str, str]:
        stdout, stderr = await self._run_interpreter_code_impl(interpreter_id="", code=code)
        if stderr:
            logger.error(f"Error running code: {stderr}")
        # Note: output_file_path parameter is not used in this implementation
        # File operations should be done within the executed code itself
        return stdout, stderr

    async def _run_bash_command_impl(self, command: str) -> str:
        """Run a bash command in the Modal sandbox.

        Args:
            command: Bash command to execute.

        Returns:
            str: Command output (stdout and stderr combined).
        """
        try:
            # Parse the command into shell and arguments
            # Use bash -c to ensure proper shell expansion and features
            process = await self.sandbox.exec.aio("bash", "-c", command)

            # Collect stdout and stderr
            stdout_lines = []
            stderr_lines = []

            # Read stdout
            async for line in process.stdout:
                stdout_lines.append(line)

            # Read stderr
            async for line in process.stderr:
                stderr_lines.append(line)

            # Wait for process to complete
            await process.wait.aio()

            # Combine output
            stdout = "".join(stdout_lines)
            stderr = "".join(stderr_lines)

            # Check return code for command failure
            if process.returncode != 0:
                error_msg = f"Command failed with exit code {process.returncode}"
                if stderr:
                    error_msg += f"\nStderr: {stderr}"
                logger.error(f"Bash command failed: {command[:100]}... - {error_msg}")
                # Include both stdout and stderr in output for debugging
                return f"{error_msg}\nStdout: {stdout}\nStderr: {stderr}"

            output = stdout + stderr

            # Log warnings if any stderr output
            if stderr:
                logger.warning(f"Bash command stderr: {stderr}")

            return output

        except Exception as e:
            error_msg = f"Failed to execute bash command: {e}"
            logger.error(f"{error_msg}. Command: {command[:100]}...")
            return error_msg


#     TODO: this needs to be implemented better
#     async def _run_typescript_code_impl(self, code: str, variables: dict[str, Any] | None = None) -> str:
#         """Run TypeScript code using ts-node.

#         Args:
#             code: TypeScript code to execute.
#             variables: Variables to pass to the TypeScript code.

#         Returns:
#             str: The command line output (stdout and stderr combined).
#         """
#         # Create a unique temporary file for the TypeScript code
#         ts_file = tempfile.mktemp(suffix=".ts", dir="/tmp")

#         # Prepare the code with variables if provided
#         full_code = ""
#         if variables:
#             # Write variables to a JSON file
#             vars_file = tempfile.mktemp(suffix=".json", dir="/tmp")
#             await self.save_file(vars_file, json.dumps(variables).encode())

#             # Prepend code to import variables
#             full_code = f"""// Auto-generated variable import
# const variables = require('{vars_file}');

# // User code starts here
# {code}
# """
#         else:
#             full_code = code

#         # Save the TypeScript code to file
#         await self.save_file(ts_file, full_code.encode())

#         try:
#             # Execute TypeScript code with ts-node
#             # First, ensure we're in the workspace directory where tsconfig.json exists
#             # Use NODE_PATH to ensure modules can be found
#             # Copy the file to workspace to ensure ts-node can find tsconfig.json
#             # NOTE: mktemp is not secure, but somehow modal cannot work well with NamedTemporaryFile
#             # FIXME: find a better way to do this, and understand why NamedTemporaryFile does not work
#             workspace_ts_file = tempfile.mktemp(suffix=".ts", dir="/workspace")
#             await self.save_file(workspace_ts_file, full_code.encode())

#             # Execute with ts-node from the workspace directory
#             command = f"cd /workspace && NODE_PATH=/workspace/node_modules ts-node --transpile-only {workspace_ts_file}"
#             output = await self._run_bash_command_impl(command)

#             # Clean up workspace file
#             await self.delete(workspace_ts_file)

#             return output

#         finally:
#             # Clean up temporary files
#             try:
#                 await self.delete(ts_file)
#                 if variables and "vars_file" in locals():
#                     await self.delete(vars_file)
#             except Exception as e:
#                 logger.warning(f"Failed to clean up temporary files: {e}")
