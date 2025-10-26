#!/usr/bin/env python3
"""
A standalone client for the sheet environment. All dependencies are included in this file, so it is really long.

NOTE(2025/10/16): this file is intended to be kept as a single file without dependencies.
The reason if before this client, and the rest of the infrastructure, is stablized, the easiest way to communicate between
Research Infra and Researchers is likely by sending files back and forth, because researchers tend to need something quick
and dirty and would need to modify here and there for their own purpose.

Forcing researchers to install a not matured python package is not a good idea yet.

As we learn from the researchers and get to understand the problem space and edge cases better, and
as the rest of the infrastructure matures, we will move this to a more mature package structure.

The main class is `SpreadsheetEnv`, which is the high-level environment for interacting with spreadsheet sessions.
"""

import asyncio
import base64
import io
import logging
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, TypedDict, Union

import aiofiles
import httpx
from pydantic import BaseModel

logger = logging.getLogger(__name__)
__version__ = "0.1.0"

# Default service URLs
DEFAULT_SESSION_URL = (
    # "https://fairies-training2--multicut-server-multicut-server.modal.run"
    # "https://fairies-training2--spreadsheet-session-api-session-api.modal.run"
    "https://fairies-dev--spreadsheet-session-api-session-api.modal.run"
)
DEFAULT_AGENT_URL = (
    "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run/agents"
)
DEFAULT_BENCHMARK_URL = (
    "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"
)
DEFAULT_VERIFICATION_URL = (
    "https://shortcut-longdev--verification-api-verification-api.modal.run"
)
# DEFAULT_API_URL = "https://automation.shortcut.ai" <- this is for excel
DEFAULT_API_URL = "https://pr-sc-2442.shortcut.ai"
ALLOWED_BEARER_TOKEN = "iloveshortcutai"


# ==================== Data Models ====================


class ClientToolResult(TypedDict):
    """Simple result container for tool execution results"""

    content: Dict[str, Any]
    artifact: Optional[Dict[str, Any]]


class TaskDefinition(TypedDict):
    """Task definition from benchmark service"""

    user_query: str
    file_uploads: list[str]
    initial_file: str


class VerificationResponse(BaseModel):
    """Response model for verification"""

    score: float
    verification_type: str
    success: bool
    error: Optional[str] = None


# ==================== Base HTTP Client ====================


class BaseHTTPClient:
    """Base HTTP client with common functionality"""

    def __init__(
        self,
        base_url: str,
        bearer_token: Optional[str] = None,
        timeout: float = 60.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.headers = {}
        if bearer_token:
            self.headers["Authorization"] = f"Bearer {bearer_token}"
        self.client = httpx.AsyncClient(timeout=timeout)

    async def close(self):
        await self.client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

    async def _get(self, endpoint: str, **kwargs) -> httpx.Response:
        url = f"{self.base_url}/{endpoint}"
        response = await self.client.get(url, headers=self.headers, **kwargs)
        return response

    async def _post(self, endpoint: str, **kwargs) -> httpx.Response:
        url = f"{self.base_url}/{endpoint}"
        response = await self.client.post(url, headers=self.headers, **kwargs)
        return response

    async def _delete(self, endpoint: str, **kwargs) -> httpx.Response:
        url = f"{self.base_url}/{endpoint}"
        response = await self.client.delete(url, headers=self.headers, **kwargs)
        return response


# ==================== Benchmark Client ====================


class BenchmarkClient(BaseHTTPClient):
    """Client for benchmark service operations"""

    def get_file_url(self, file_path: str) -> str:
        """
        Get the full URL for a file from the benchmark service.

        Args:
            file_path: Relative file path

        Returns:
            Full URL to the file
        """
        return f"{self.base_url}/files/{file_path}"

    async def get_task_definition(self, task_id: str) -> TaskDefinition:
        """
        Get task definition from benchmark service.

        Args:
            task_id: Task identifier

        Returns:
            TaskDefinition with user_query, file_uploads, and initial_file
        """
        logger.info(f"Getting task definition for {task_id}")
        response = await self._get(f"tests/{task_id}")
        if not response.is_success:
            raise Exception(f"Failed to get task definition: {response.status_code}")
        try:
            data = response.json()
        except Exception as e:
            raise Exception(f"Failed to parse task definition: {e}")
        return TaskDefinition(
            user_query=data["user_query"],
            file_uploads=data.get("file_uploads", []),
            initial_file=data["initial_file"].lstrip("/"),
        )


# ==================== Verification Client ====================


class VerificationClient(BaseHTTPClient):
    """Client for programmatic verification"""

    async def verify_with_bytes(
        self,
        task_id: str,
        file_bytes: bytes,
        benchmark_id: Optional[str] = None,
        summarize: bool = False,
        annotate_file_path: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """
        Verify output file bytes against task's golden file.

        Args:
            task_id: Task identifier
            file_bytes: File bytes to verify
            benchmark_id: Optional benchmark ID for tracking
            summarize: Whether to generate AI summary (expensive)
            annotate_file_path: Optional path to save annotated file

        Returns:
            Dict with success, score, verification_type, annotated_file, etc.
        """
        logger.info(f"Verifying task {task_id} with provided bytes")

        # Prepare multipart form data
        # Note: Wrap bytes in BytesIO to make it file-like for httpx
        files = {
            "output_file": (
                "output.xlsx",
                io.BytesIO(file_bytes),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        }
        data = {
            "task_id": task_id,
            "summarize": str(summarize).lower(),
        }
        if benchmark_id:
            data["benchmark_id"] = benchmark_id

        # Call verification API
        response = await self._post(
            "learning/verify-with-file",
            files=files,
            data=data,
        )
        result = response.json()

        # # Save annotated file if path provided
        # TODO: verify this is working
        # if annotate_file_path and "annotated_file" in result:
        #     await self._save_annotated_file(
        #         result["annotated_file"], annotate_file_path
        #     )

        return result

    async def verify_with_file(
        self,
        task_id: str,
        file_path: Union[str, Path],
        benchmark_id: Optional[str] = None,
        summarize: bool = False,
        annotate_file_path: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """
        Verify output file against task's golden file.

        Args:
            task_id: Task identifier
            file_path: Path to agent output file to verify
            benchmark_id: Optional benchmark ID for tracking
            summarize: Whether to generate AI summary (expensive)
            annotate_file_path: Optional path to save annotated file

        Returns:
            Dict with success, score, verification_type, annotated_file, etc.
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        logger.info(f"Verifying task {task_id} with file {file_path}")

        # Read file asynchronously
        async with aiofiles.open(file_path, "rb") as f:
            file_bytes = await f.read()

        # Delegate to verify_with_bytes
        return await self.verify_with_bytes(
            task_id=task_id,
            file_bytes=file_bytes,
            benchmark_id=benchmark_id,
            summarize=summarize,
            annotate_file_path=annotate_file_path,
        )

    async def _save_annotated_file(
        self, annotated_file_data: Dict[str, Any], save_path: Union[str, Path]
    ) -> None:
        """Save base64-encoded annotated file asynchronously"""
        content_base64 = annotated_file_data["content_base64"]
        content_bytes = base64.b64decode(content_base64)

        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)

        async with aiofiles.open(save_path, "wb") as f:
            await f.write(content_bytes)

        logger.info(
            f"Saved annotated file ({annotated_file_data['size_bytes']} bytes) to {save_path}"
        )


# ==================== Agent Client ====================


class AgentClient(BaseHTTPClient):
    """Client for agent operations"""

    async def execute_code(
        self,
        code: str,
        tool_call_id: str,
        session_id: str,
        description: str = "Execute code",
        timeout: int = 300,
    ) -> ClientToolResult:
        """
        Execute code via the agent.

        Args:
            code: JavaScript code to execute
            tool_call_id: Unique tool call identifier
            session_id: Session identifier
            description: Optional description
            timeout: Maximum time to wait for result in seconds (default: 300)

        Returns:
            ClientToolResult with execution results
        """
        logger.info(f"Executing code for session {session_id}")

        # Post the execute code event
        await self.post_custom_event(
            session_id,
            "execute-code",
            {
                "tool_call_id": tool_call_id,
                "code": code,
            },
        )

        # Wait for result
        try:
            result = await self._get_tool_result(tool_call_id, timeout=timeout)
        except Exception as e:
            logger.error(f"Code execution failed: {e}")
            result = ClientToolResult(
                content={
                    "status": "ERROR",
                    "detail": f"Code execution timed out or failed: {e}",
                    "logs": [],
                },
                artifact=None,
            )

        return result

    async def restore_checkpoint(
        self, tool_call_id: str, checkpoint_id: str, session_id: str, timeout: int = 300
    ) -> ClientToolResult:
        """Restore a checkpoint

        Args:
            tool_call_id: Unique tool call identifier
            checkpoint_id: Checkpoint identifier to restore
            session_id: Session identifier
            timeout: Maximum time to wait for result in seconds (default: 300)
        """
        logger.info(
            f"A new tool call {tool_call_id} is created to restore checkpoint {checkpoint_id}"
        )
        await self.post_custom_event(
            session_id,
            "restore",
            {"tool_call_id": tool_call_id, "checkpoint_id": checkpoint_id},
        )
        # Wait for result
        try:
            result = await self._get_tool_result(tool_call_id, timeout=timeout)
        except Exception as e:
            logger.error(f"Code execution failed: {e}")
            result = ClientToolResult(
                content={
                    "status": "ERROR",
                    "detail": f"Code execution timed out or failed: {e}",
                    "logs": [],
                },
                artifact=None,
            )

        return result

    async def _get_tool_result(
        self, tool_call_id: str, timeout: int = 300
    ) -> ClientToolResult:
        """Wait for and get a tool execution result using short polling"""
        logger.info(f"Getting tool result for {tool_call_id}")

        url = f"{self.base_url}/{tool_call_id}/exec"
        poll_interval = 1.0  # Poll every 1 second
        # Request timeout needs to account for:
        # 1. Server-side polling/waiting time
        # 2. Serialization of potentially large artifacts (checkpoints)
        # 3. Network transmission time
        request_timeout = 10.0
        start_time = time.time()

        while True:
            elapsed = time.time() - start_time
            if elapsed >= timeout:
                raise Exception(
                    f"Timeout waiting for code after {elapsed:.1f}s, may make code execution smaller and faster"
                )

            # Calculate remaining time for this request
            remaining = timeout - elapsed
            current_request_timeout = min(request_timeout, remaining)

            try:
                # Make request with short timeout
                response = await self.client.get(
                    url,
                    params={"timeout": int(current_request_timeout)},
                    headers=self.headers,
                    # Add extra buffer for network latency and potential delays
                    timeout=current_request_timeout + 30.0,
                )

                if response.is_success:
                    logger.info(
                        f"Result received for tool call ID: {tool_call_id} after {elapsed:.1f}s"
                    )
                    return ClientToolResult(**response.json())
                elif response.status_code == 408:
                    # Timeout from server, retry
                    logger.debug(
                        f"Server timeout for {tool_call_id}, retrying... (elapsed: {elapsed:.1f}s)"
                    )
                else:
                    # Other error, raise it
                    response.raise_for_status()

            except httpx.TimeoutException:
                # HTTP timeout, retry
                logger.debug(
                    f"HTTP timeout for {tool_call_id}, retrying... (elapsed: {elapsed:.1f}s)"
                )
            except Exception as e:
                logger.error(f"Error getting tool result: {e}")
                raise Exception(f"Error getting tool result: {e}")

            # Wait before next poll
            await asyncio.sleep(poll_interval)

    async def post_custom_event(
        self, client_id: str, event_name: str, event_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Post a custom event"""
        logger.info(f"Posting custom event '{event_name}' for client {client_id}")

        event = {"name": event_name, "data": event_data}
        response = await self._post(
            f"{client_id}/events",
            json=event,
        )
        return response.json()

    async def get_checkpoint(self, checkpoint_id: str) -> bytes | None:
        """
        Get a checkpoint file.

        Args:
            checkpoint_id: Checkpoint identifier. This corresponds to the tool call id.

        Returns:
            Checkpoint file bytes
        """
        logger.info(f"Getting checkpoint {checkpoint_id}")
        response = await self._get(f"{checkpoint_id}/checkpoint")
        if not response.is_success:
            logger.error(
                f"Failed to get checkpoint: {response.status_code}\n{response.text}"
            )
            return None
        try:
            # NOTE: do not need to decode with base64
            return response.content
        except Exception as e:
            raise Exception(f"Failed to parse checkpoint: {e}")


# ==================== Sheet Session Client ====================


class SheetSessionClient(BaseHTTPClient):
    """Client for sheet session management"""

    async def create_session(
        self,
        session_id: str,
        spreadsheet_type: str,
        init_file_url: Optional[str] = None,
        vm_id: Optional[str] = None,
        api_url: str = DEFAULT_API_URL,
        agent_url: str = DEFAULT_AGENT_URL,
        use_proxy: bool = True,
    ) -> Dict[str, Any]:
        """Create a new spreadsheet session

        Args:
            session_id: Session identifier
            spreadsheet_type: Type of spreadsheet (spreadjs, excel, etc.)
            init_file_url: Optional initial file URL
            vm_id: Optional VM ID to reuse
            api_url: Spreadsheet API URL
            agent_url: Agent URL (ignored when use_proxy=True)
            use_proxy: If True, use session_api proxy URLs. If False, use direct tunnel URLs.

        Raises:
            Exception: If the session creation fails
        """
        logger.info(f"Creating session {session_id} (use_proxy={use_proxy})")

        payload = {
            "session_id": session_id,
            "spreadsheet_type": spreadsheet_type,
            "api_url": api_url,
            "agent_url": agent_url,
            "use_proxy": use_proxy,
        }
        if vm_id:
            payload["vm_id"] = vm_id
        if init_file_url:
            payload["init_file_url"] = init_file_url

        response = await self._post("sessions", json=payload)
        print(f"create_session response: {response.text}")
        if not response.is_success:
            logger.error(
                f"Failed to create session: {response.status_code}\n{response.text}"
            )
            raise Exception(
                f"Failed to create session: {response.status_code}\n{response.text}"
            )
        return response.json()

    async def get_session(self, session_id: str) -> Dict[str, Any] | None:
        """Get session details"""
        logger.info(f"Getting session {session_id}")
        response = await self._get(f"sessions/{session_id}")
        if not response.is_success:
            logger.error(
                f"Failed to get session: {response.status_code}\n{response.text}"
            )
            return None
        return response.json()

    async def delete_session(self, session_id: str) -> Dict[str, Any] | None:
        """Delete a session"""
        logger.info(f"Deleting session {session_id}")
        response = await self._delete(f"sessions/{session_id}")
        if not response.is_success:
            logger.error(
                f"Failed to delete session: {response.status_code}\n{response.text}"
            )
            return None
        return response.json()

    async def get_checkpoint(self, session_id: str, use_proxy: bool = True) -> bytes | None:
        """
        Download the current checkpoint file from the session.
        NOTE: this is only supported for spreadjs sessions.

        Args:
            session_id: Session identifier
            use_proxy: If True, use session_api proxy (default). If False, use direct tunnel URL.

        Returns:
            Checkpoint file bytes (Excel file)
        """
        logger.info(f"Downloading checkpoint for session {session_id} (use_proxy={use_proxy})")

        if use_proxy:
            # Use proxy route through session API
            url = f"{self.base_url}/sessions/{session_id}/download_checkpoint"
            logger.info(f"Using session API proxy at {url}")
            response = await self._post(url, headers=self.headers)
        else:
            # Fallback: Direct tunnel access
            session = await self.get_session(session_id)
            if not session:
                logger.error(f"Session {session_id} not found")
                return None
            tunnel_url = session.get("tunnel_url")
            if not tunnel_url:
                logger.error(f"Tunnel URL not available for session {session_id}")
                return None
            url = f"{tunnel_url}/sessions/{session_id}/download_checkpoint"
            logger.info(f"Using direct tunnel URL at {url}")
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=self.headers)

        if not response.is_success:
            logger.error(
                f"Failed to download checkpoint: {response.status_code}\n{response.text}"
            )
            return None
        return response.content


# ==================== Spreadsheet Environment ====================


class SpreadsheetEnv:
    """
    High-level environment for interacting with spreadsheet sessions.

    This class combines all four components:
    1. Benchmark - Task information
    2. Verification - Output verification
    3. Agent - Code execution
    4. Sheet - Session management
    """

    def __init__(
        self,
        initial_file_path: Optional[str] = None,
        *,
        spreadsheet_type: str = "spreadjs",
        session_id: Optional[str] = None,
        timeout_seconds: int = 30,
        session_base_url: str = DEFAULT_SESSION_URL,
        agent_base_url: str = DEFAULT_AGENT_URL,
        benchmark_base_url: str = DEFAULT_BENCHMARK_URL,
        verification_base_url: str = DEFAULT_VERIFICATION_URL,
        bearer_token: Optional[str] = ALLOWED_BEARER_TOKEN,
        use_proxy: bool = True,
    ):
        """
        Initialize the spreadsheet environment.

        Args:
            initial_file_path: Path to initial/template file (URL or relative path)
            session_id: Session identifier (auto-generated if not provided)
            timeout_seconds: Timeout for API calls
            session_base_url: Base URL for session API
            agent_base_url: Base URL for agent API
            benchmark_base_url: Base URL for benchmark service
            verification_base_url: Base URL for verification service
            bearer_token: Bearer token for authentication
            use_proxy: If True, use session_api proxy (default). If False, use direct tunnel URLs.
        """
        self.initial_file_path = initial_file_path
        self.session_id = session_id or f"env-{uuid.uuid4().hex[:8]}"
        self.timeout_seconds = timeout_seconds
        self.spreadsheet_type = spreadsheet_type
        self.use_proxy = use_proxy
        # Initialize clients
        # Session client needs longer timeout for POST /sessions (browser startup + file upload)
        self.session_client = SheetSessionClient(
            base_url=session_base_url,
            bearer_token=bearer_token,
            # At least 180 seconds for session creation
            timeout=max(timeout_seconds, 180),
        )
        self.agent_client = AgentClient(
            base_url=agent_base_url,
            bearer_token=bearer_token,
            timeout=timeout_seconds,
        )
        self.benchmark_client = BenchmarkClient(
            base_url=benchmark_base_url,
            bearer_token=bearer_token,
            timeout=timeout_seconds,
        )
        self.verification_client = VerificationClient(
            base_url=verification_base_url,
            bearer_token=bearer_token,
            timeout=300,  # Longer timeout for verification
        )

        # Session state
        self._session_ready = False
        self.tool_call_sequence = []
        self.tunnel_url = None  # Sandbox URL for direct access

    async def close(self):
        """Close all HTTP clients"""
        await self.session_client.close()
        await self.agent_client.close()
        await self.benchmark_client.close()
        await self.verification_client.close()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

    # ==================== Sheet Session Methods ====================

    async def setup(
        self,
        timeout_seconds: int = 120,
        poll_seconds: int = 5,
        *,
        vm_id: Optional[str] = None,
        api_url: str = DEFAULT_API_URL,
        agent_url: str = DEFAULT_AGENT_URL,
    ) -> bool:
        """
        Set up the environment by creating a session and waiting for it to be ready.

        Args:
            timeout_seconds: Maximum time to wait for session to be ready
            poll_seconds: Polling interval

        Returns:
            True if setup successful, False otherwise
        """
        return await self.start_session(
            timeout_seconds=timeout_seconds,
            poll_seconds=poll_seconds,
            vm_id=vm_id,
            api_url=api_url,
            agent_url=agent_url,
        )

    async def start_session(
        self,
        timeout_seconds: int = 30,
        poll_seconds: int = 5,
        *,
        vm_id: Optional[str] = None,
        api_url: str = DEFAULT_API_URL,
        agent_url: str = DEFAULT_AGENT_URL,
    ):
        """Create a new spreadsheet session

        Args:
            timeout_seconds: Maximum time to wait for session to be ready
            poll_seconds: Polling interval
            vm_id: [optional] Pin the VM ID to use for the session
            api_url: [optional] Spreadsheet API URL (frontend api) to use for the session
            agent_url: [optional] Agent URL (backend api) to use for the session
        """
        try:
            # Prepare init_file_url if we have an initial_file_path
            init_file_url = None
            if self.initial_file_path:
                if self.initial_file_path.startswith("http"):
                    init_file_url = self.initial_file_path
                else:
                    init_file_url = self.benchmark_client.get_file_url(
                        self.initial_file_path
                    )

            response = await self.session_client.create_session(
                session_id=self.session_id,
                spreadsheet_type=self.spreadsheet_type,
                init_file_url=init_file_url,
                api_url=api_url,
                agent_url=agent_url,
                vm_id=vm_id,
                use_proxy=self.use_proxy,
            )

            logger.info(f"Session created: {response}")

            # Store tunnel_url for fallback access if needed
            if "tunnel_url" in response:
                self.tunnel_url = response["tunnel_url"]
                logger.info(f"Tunnel URL stored: {self.tunnel_url}")

            # Use the agent_url returned by the session service (points to session_api proxy)
            if "agent_url" in response:
                self.agent_client.base_url = response["agent_url"]
                logger.info(
                    f"Agent client updated to use proxy URL: {response['agent_url']}"
                )

        except Exception as exc:
            logger.error(f"Failed to start session: {exc}")
            raise

        if timeout_seconds:
            ready = await self.wait_for_session(timeout_seconds, poll_seconds)
            if not ready:
                logger.error("Session did not become ready in time")
                return False

        self._session_ready = True
        return True

    async def reset_session(self):
        """Reset the session to its initial state"""

        # NOTE: this approach is to directly load the initial checkpoint by
        # Assuming that the intial checkpoint is the original spreadsheet. This assumption may work
        # because the first tool call could be "get_summary".
        # A different approach would be really just restart the spreadsheet because it
        # does have the initial file path. However, that would re-allocate a new Excel Actor in a different VM.
        await self.agent_client.restore_checkpoint(
            tool_call_id=uuid.uuid4().hex[:16],
            checkpoint_id=self.tool_call_sequence[0],
            session_id=self.session_id,
        )

        self.tool_call_sequence = []

    async def wait_for_session(
        self, timeout_seconds: int = 30, poll_seconds: int = 5
    ) -> bool:
        """
        Wait for the session to become ready.

        Args:
            timeout_seconds: Maximum time to wait
            poll_seconds: Polling interval

        Returns:
            True if session is ready, False if timeout
        """
        start_time = time.time()
        deadline = start_time + timeout_seconds
        session = None
        attempt = 0

        logger.info(
            f"Waiting for session {self.session_id} to become ready "
            f"(timeout: {timeout_seconds}s, poll_interval: {poll_seconds}s)"
        )

        while time.time() < deadline:
            attempt += 1
            elapsed = time.time() - start_time
            remaining = deadline - time.time()

            logger.info(
                f"Session readiness check attempt {attempt} "
                f"(elapsed: {elapsed:.1f}s, remaining: {remaining:.1f}s)"
            )

            try:
                session = await self.session_client.get_session(self.session_id)
                if not session:
                    logger.error(f"Session {self.session_id} not found")
                    raise Exception(f"Session {self.session_id} not found")

                logger.debug(f"Session response: {session}")

                if session.get("status") == "active" and session.get("is_alive"):
                    logger.info(
                        f"✓ Session {self.session_id} is ready after {elapsed:.1f}s "
                        f"({attempt} attempts)"
                    )
                    return True

                # Log detailed state information
                print(f"session data: {session}")
                status = session.get("status", "unknown")
                is_alive = session.get("is_alive", False)
                vm_id = session.get("vm_id", "unknown")
                last_lease = session.get("last_lease", "never")

                logger.info(
                    f"Session not ready - status: {status}, alive: {is_alive}, "
                    f"vm_id: {vm_id}, last_lease: {last_lease}. "
                    f"Retrying in {poll_seconds}s... ({remaining:.1f}s remaining)"
                )

            except Exception as e:
                logger.warning(
                    f"Error checking session status (attempt {attempt}): {e}. "
                    f"Retrying in {poll_seconds}s..."
                )

            await asyncio.sleep(poll_seconds)

        # Timeout occurred
        elapsed = time.time() - start_time
        if not session:
            logger.error(
                f"✗ Session {self.session_id} not found after {elapsed:.1f}s "
                f"({attempt} attempts)"
            )
        else:
            logger.error(
                f"✗ Session {self.session_id} did not become ready after {elapsed:.1f}s "
                f"({attempt} attempts). Final state: {session}"
            )

        return False

    async def get_session(self) -> Optional[Dict[str, Any]]:
        """
        Get the current session details.

        Returns:
            Session dict or None if not found
        """
        if not self.session_id:
            return None

        try:
            return await self.session_client.get_session(self.session_id)
        except Exception as e:
            logger.warning(f"Failed to get session: {e}")
            return None

    async def stop_session(self) -> ClientToolResult:
        """
        Stop the session by deleting it.

        Returns:
            ClientToolResult with status
        """
        try:
            await self.session_client.delete_session(self.session_id)
            logger.info(f"Session {self.session_id} stopped")
            self._session_ready = False
            return ClientToolResult(
                content={
                    "status": "SUCCESS",
                    "detail": "Session deleted successfully",
                    "logs": [],
                },
                artifact=None,
            )
        except Exception as e:
            logger.error(f"Failed to stop session: {e}")
            return ClientToolResult(
                content={
                    "status": "ERROR",
                    "detail": f"Exception during stop: {e}",
                    "logs": [],
                },
                artifact=None,
            )

    async def teardown(self) -> ClientToolResult:
        """Alias for stop_session"""
        return await self.stop_session()

    async def get_workbook_summary(self) -> str:
        """
        Get a summary of the current workbook state.

        Returns:
            Summary string or error message
        """
        code = """async function execute() {
            const summary = await workbook.getSummary();
            console.log(summary);
            return summary;
        }
        """

        tool_call_id = f"call_summary_{uuid.uuid4().hex[:16]}"
        self.tool_call_sequence.append(tool_call_id)
        result = await self.agent_client.execute_code(
            code=code,
            tool_call_id=tool_call_id,
            session_id=self.session_id,
            description="Get workbook summary",
        )

        logger.info(f"Workbook summary result: {result['content']}")

        if result["content"].get("status") != "SUCCESS":
            return "Error Fetching Workbook Summary"

        if details := result["content"].get("details"):
            return details

        logs = result["content"].get("logs", ["No logs returned"])
        return logs[0] if logs else "No summary available"

    # ==================== Agent Methods ====================

    async def execute_code(
        self, code: str, description: str = "Execute code", timeout: int = 300
    ) -> ClientToolResult:
        """
        Execute JavaScript code on the spreadsheet.

        Args:
            code: JavaScript code to execute
            description: Optional description
            timeout: Maximum time to wait for result in seconds (default: 300)

        Returns:
            ClientToolResult with execution results
        """
        tool_call_id = f"call_code_{uuid.uuid4().hex[:16]}"
        self.tool_call_sequence.append(tool_call_id)
        return await self.agent_client.execute_code(
            code=code,
            tool_call_id=tool_call_id,
            session_id=self.session_id,
            description=description,
            timeout=timeout,
        )

    async def restore_checkpoint(self, checkpoint_id: str):
        """
        Restore a checkpoint.

        Args:
            tool_call_id: Tool call identifier
        """
        tool_call_id = f"call_cpkt_{uuid.uuid4().hex[:16]}"
        self.tool_call_sequence.append(tool_call_id)
        return await self.agent_client.restore_checkpoint(
            tool_call_id=tool_call_id,
            checkpoint_id=checkpoint_id,
            session_id=self.session_id,
        )

    async def get_checkpoint(self, checkpoint_id: str) -> bytes:
        """
        Get a checkpoint file.

        Args:
            checkpoint_id: Checkpoint identifier

        Returns:
            Checkpoint file bytes
        """
        if self.spreadsheet_type == "excel":
            return await self.agent_client.get_checkpoint(checkpoint_id)
        else:
            # NOTE: this is only supported for spreadjs sessions.
            # Use proxy or direct tunnel based on use_proxy setting
            return await self.session_client.get_checkpoint(
                self.session_id, use_proxy=self.use_proxy
            )

    # ==================== Verification Methods ====================

    async def verify_with_bytes(
        self,
        task_id: str,
        file_bytes: bytes,
        benchmark_id: Optional[str] = None,
        summarize: bool = False,
        annotate_file_path: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """
        Verify output file bytes against task's golden file.

        Args:
            task_id: Task identifier
            file_bytes: File bytes to verify
            benchmark_id: Optional benchmark ID for tracking
            summarize: Whether to generate AI summary (expensive)
            annotate_file_path: Optional path to save annotated file

        Returns:
            Dict with success, score, verification_type, etc.
        """
        return await self.verification_client.verify_with_bytes(
            task_id=task_id,
            file_bytes=file_bytes,
            benchmark_id=benchmark_id,
            summarize=summarize,
            annotate_file_path=annotate_file_path,
        )

    async def verify_with_file(
        self,
        task_id: str,
        file_path: Union[str, Path],
        benchmark_id: Optional[str] = None,
        summarize: bool = False,
        annotate_file_path: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """
        Verify output file against task's golden file.

        Args:
            task_id: Task identifier
            file_path: Path to output file to verify
            benchmark_id: Optional benchmark ID for tracking
            summarize: Whether to generate AI summary (expensive)
            annotate_file_path: Optional path to save annotated file

        Returns:
            Dict with success, score, verification_type, etc.
        """
        return await self.verification_client.verify_with_file(
            task_id=task_id,
            file_path=file_path,
            benchmark_id=benchmark_id,
            summarize=summarize,
            annotate_file_path=annotate_file_path,
        )

    # ==================== Class Methods ====================

    @classmethod
    async def from_task(
        cls,
        task_id: str,
        *,
        session_id: Optional[str] = None,
        timeout_seconds: int = 30,
        session_base_url: str = DEFAULT_SESSION_URL,
        agent_base_url: str = DEFAULT_AGENT_URL,
        benchmark_base_url: str = DEFAULT_BENCHMARK_URL,
        verification_base_url: str = DEFAULT_VERIFICATION_URL,
        bearer_token: Optional[str] = ALLOWED_BEARER_TOKEN,
        use_proxy: bool = True,
    ) -> tuple["SpreadsheetEnv", TaskDefinition]:
        """
        Create a SpreadsheetEnv from a task ID.

        This fetches the task definition from the benchmark service and
        creates an environment with the initial file pre-configured.

        Args:
            task_id: Task ID to fetch from benchmark service
            session_id: Optional session identifier
            timeout_seconds: Timeout for API calls
            session_base_url: Base URL for session API
            agent_base_url: Base URL for agent API
            benchmark_base_url: Base URL for benchmark service
            verification_base_url: Base URL for verification service
            bearer_token: Bearer token for authentication
            use_proxy: If True, use session_api proxy (default). If False, use direct tunnel URLs.

        Returns:
            Tuple of (SpreadsheetEnv, TaskDefinition)

        Usage:
            env, task = await SpreadsheetEnv.from_task("task-123")
            await env.setup()
            print(task["user_query"])
            await env.teardown()
        """
        logger.info(f"Creating environment from task_id: {task_id}")

        # Fetch task definition
        async with BenchmarkClient(
            base_url=benchmark_base_url,
            bearer_token=bearer_token,
            timeout=timeout_seconds,
        ) as client:
            task_def = await client.get_task_definition(task_id)

        # Create environment with initial file
        env = cls(
            initial_file_path=task_def["initial_file"],
            session_id=session_id,
            timeout_seconds=timeout_seconds,
            session_base_url=session_base_url,
            agent_base_url=agent_base_url,
            benchmark_base_url=benchmark_base_url,
            verification_base_url=verification_base_url,
            bearer_token=bearer_token,
            use_proxy=use_proxy,
        )

        return env, task_def


# ==================== Standalone Helper Functions ====================


async def get_task_info(
    task_id: str,
    benchmark_base_url: str = DEFAULT_BENCHMARK_URL,
    timeout_seconds: int = 30,
    bearer_token: Optional[str] = ALLOWED_BEARER_TOKEN,
) -> TaskDefinition:
    """
    Fetch task definition without creating an environment.

    Args:
        task_id: Task ID to fetch
        benchmark_base_url: Base URL for benchmark service
        timeout_seconds: Timeout for API calls
        bearer_token: Bearer token for authentication

    Returns:
        TaskDefinition with user_query, file_uploads, and initial_file

    Usage:
        task_info = await get_task_info("task-123")
        print(f"Task: {task_info['user_query']}")
        print(f"Initial file: {task_info['initial_file']}")
    """
    async with BenchmarkClient(
        base_url=benchmark_base_url,
        bearer_token=bearer_token,
        timeout=timeout_seconds,
    ) as client:
        return await client.get_task_definition(task_id)
