"""Client for agent service operations."""

import asyncio
import logging
import time
from typing import Any, Optional

import httpx

from sheet_env_sdk import constants
from sheet_env_sdk.clients.base import BaseHTTPClient
from sheet_env_sdk.exceptions import ExecutionError, NetworkError, TimeoutError
from sheet_env_sdk.models import ClientToolResult, ToolCallContent

logger = logging.getLogger(__name__)


class AgentClient(BaseHTTPClient):
    """Client for agent service operations.

    Handles:
    - Executing JavaScript code in spreadsheet environment
    - Restoring checkpoints
    - Retrieving checkpoint files
    - Posting custom events
    """

    async def execute_code(
        self,
        code: str,
        tool_call_id: str,
        session_id: str,
        description: str = "Execute code",
        timeout: int = constants.DEFAULT_CODE_EXECUTION_TIMEOUT,
    ) -> ClientToolResult:
        """Execute JavaScript code via the agent and wait for result.

        This is a convenience method that calls submit_code() + get_result().
        For non-blocking execution, use submit_code() directly.

        Args:
            code: JavaScript code to execute (must define async execute() function)
            tool_call_id: Unique tool call identifier
            session_id: Session identifier
            description: Optional description of what the code does
            timeout: Maximum time to wait for result in seconds (default: 300)

        Returns:
            ClientToolResult with execution results (never raises exceptions)
        """
        try:
            # Submit code for execution
            await self.submit_code(
                code=code,
                tool_call_id=tool_call_id,
                session_id=session_id,
                description=description,
            )

            # Wait for and return result
            return await self.get_result(tool_call_id=tool_call_id, timeout=timeout)

        except TimeoutError as e:
            logger.error(f"Code execution timed out after {timeout}s for {tool_call_id}: {e}")
            return ClientToolResult(
                content=ToolCallContent(
                    status="ERROR",
                    detail=str(e),
                    logs=[],
                ),
                artifact=None,
            )

        except ExecutionError as e:
            logger.error(f"Code execution failed for {tool_call_id}: {e}")
            return ClientToolResult(
                content=ToolCallContent(
                    status="ERROR",
                    detail=f"Code execution failed: {str(e)}",
                    logs=[],
                ),
                artifact=None,
            )

        except NetworkError as e:
            logger.error(f"Network error during code execution for {tool_call_id}: {e}")
            return ClientToolResult(
                content=ToolCallContent(
                    status="ERROR",
                    detail=f"Network error during code execution: {str(e)}",
                    logs=[],
                ),
                artifact=None,
            )

        except Exception as e:
            logger.error(f"Unexpected error during code execution for {tool_call_id}: {e}")
            return ClientToolResult(
                content=ToolCallContent(
                    status="ERROR",
                    detail=f"Unexpected error during code execution: {str(e)}",
                    logs=[],
                ),
                artifact=None,
            )

    async def submit_code(
        self,
        code: str,
        tool_call_id: str,
        session_id: str,
        description: str = "Execute code",
    ) -> str:
        """Submit JavaScript code for execution without waiting for result.

        This is a cleaner API for non-blocking execution compared to execute_code(blocking=False).
        Use get_result() to poll for the result when ready.

        Args:
            code: JavaScript code to execute (must define async execute() function)
            tool_call_id: Unique tool call identifier
            session_id: Session identifier
            description: Optional description of what the code does

        Returns:
            The tool_call_id for later retrieval with get_result()

        Raises:
            NetworkError: If request fails
        """
        logger.info(f"Submitting code for session {session_id} (tool_call_id: {tool_call_id})")

        # Post the execute code event
        await self.post_custom_event(
            client_id=session_id,
            event_name="execute-code",
            event_data={
                "tool_call_id": tool_call_id,
                "code": code,
            },
        )

        logger.info(f"Code submitted for {tool_call_id}")
        return tool_call_id

    async def get_result(
        self,
        tool_call_id: str,
        timeout: int = constants.DEFAULT_CODE_EXECUTION_TIMEOUT,
    ) -> ClientToolResult:
        """Get the result of a previously submitted execution.

        Use this after submit_code() to poll for results.

        Args:
            tool_call_id: Tool call identifier to get result for
            timeout: Maximum time to wait for result in seconds (default: 300)

        Returns:
            ClientToolResult with execution results

        Raises:
            TimeoutError: If polling times out
            ExecutionError: If execution fails
            NetworkError: If network error occurs
        """
        logger.info(f"Getting result for tool_call_id: {tool_call_id}")
        return await self._get_tool_result(tool_call_id, timeout=timeout)

    async def restore_checkpoint(
        self,
        tool_call_id: str,
        checkpoint_id: str,
        session_id: str,
        timeout: int = constants.DEFAULT_CHECKPOINT_RESTORE_TIMEOUT,
    ) -> ClientToolResult:
        """Restore a checkpoint and wait for result.

        Args:
            tool_call_id: Unique tool call identifier for this restore operation
            checkpoint_id: Checkpoint identifier to restore (previous tool_call_id)
            session_id: Session identifier
            timeout: Maximum time to wait for result in seconds (default: 300)

        Returns:
            ClientToolResult with restore results (never raises exceptions)
        """
        logger.info(
            f"Restoring checkpoint {checkpoint_id} for session {session_id} "
            f"(tool_call_id: {tool_call_id})"
        )

        try:
            # Post restore event
            await self.post_custom_event(
                client_id=session_id,
                event_name="restore",
                event_data={
                    "tool_call_id": tool_call_id,
                    "checkpoint_id": checkpoint_id,
                },
            )

            # Wait for and return result
            return await self.get_result(tool_call_id=tool_call_id, timeout=timeout)

        except TimeoutError as e:
            logger.error(f"Checkpoint restore timed out after {timeout}s for {tool_call_id}: {e}")
            return ClientToolResult(
                content=ToolCallContent(
                    status="ERROR",
                    detail=str(e),
                    logs=[],
                ),
                artifact=None,
            )

        except ExecutionError as e:
            logger.error(f"Checkpoint restore execution failed for {tool_call_id}: {e}")
            return ClientToolResult(
                content=ToolCallContent(
                    status="ERROR",
                    detail=f"Checkpoint restore execution failed: {str(e)}",
                    logs=[],
                ),
                artifact=None,
            )

        except NetworkError as e:
            logger.error(f"Network error during checkpoint restore for {tool_call_id}: {e}")
            return ClientToolResult(
                content=ToolCallContent(
                    status="ERROR",
                    detail=f"Network error during checkpoint restore: {str(e)}",
                    logs=[],
                ),
                artifact=None,
            )

        except Exception as e:
            logger.error(f"Unexpected error during checkpoint restore for {tool_call_id}: {e}")
            return ClientToolResult(
                content=ToolCallContent(
                    status="ERROR",
                    detail=f"Unexpected error during checkpoint restore: {str(e)}",
                    logs=[],
                ),
                artifact=None,
            )

    async def _get_tool_result(
        self,
        tool_call_id: str,
        timeout: int = constants.DEFAULT_CODE_EXECUTION_TIMEOUT,
    ) -> ClientToolResult:
        """Wait for and get a tool execution result using polling.

        Args:
            tool_call_id: Tool call identifier to poll for
            timeout: Maximum time to wait in seconds

        Returns:
            ClientToolResult with execution results

        Raises:
            ExecutionError: If timeout is reached
        """
        logger.info(f"Polling for tool result: {tool_call_id}")

        poll_interval = constants.DEFAULT_POLL_INTERVAL
        request_timeout = constants.DEFAULT_POLL_REQUEST_TIMEOUT
        start_time = time.time()
        poll_count = 0

        # Calculate how many polls to wait before logging progress (~30 seconds)
        progress_log_interval = max(1, int(30.0 / poll_interval))

        while True:
            elapsed = time.time() - start_time
            poll_count += 1

            # Log progress every ~30 seconds to avoid log spam
            if poll_count % progress_log_interval == 0:
                progress_pct = (elapsed / timeout * 100) if timeout > 0 else 0
                logger.info(
                    f"Still waiting for {tool_call_id}: {elapsed:.1f}s elapsed "
                    f"({progress_pct:.1f}% of {timeout}s timeout), poll #{poll_count}"
                )

            if elapsed >= timeout:
                logger.error(
                    f"Timeout waiting for {tool_call_id} after {elapsed:.1f}s ({poll_count} polls)"
                )
                raise TimeoutError(
                    f"Timeout waiting for tool result after {elapsed:.1f}s. "
                    f"Consider making code execution smaller/faster or increasing timeout."
                )

            # Calculate remaining time for this request
            remaining = timeout - elapsed
            current_request_timeout = min(request_timeout, remaining)

            try:
                # Direct client call (not _get) because 408 needs special handling
                response = await self.client.get(
                    f"{self.base_url}/{tool_call_id}/exec",
                    params={"timeout": int(current_request_timeout)},
                    headers=self.headers,
                    timeout=httpx.Timeout(current_request_timeout + 30.0),
                )

                if response.is_success:
                    logger.info(
                        f"Tool result received for {tool_call_id} after {elapsed:.1f}s ({poll_count} polls)"
                    )
                    data = response.json()
                    return ClientToolResult(**data)

                elif response.status_code == constants.HTTP_STATUS_TIMEOUT:
                    # Server timeout, retry
                    logger.debug(
                        f"Server timeout for {tool_call_id}, retrying... (elapsed: {elapsed:.1f}s, poll #{poll_count})"
                    )

                else:
                    # Other HTTP error
                    response.raise_for_status()

            except httpx.TimeoutException:
                # HTTP client timeout, retry
                logger.debug(
                    f"HTTP timeout for {tool_call_id}, retrying... (elapsed: {elapsed:.1f}s, poll #{poll_count})"
                )

            except httpx.HTTPStatusError as e:
                # Non-408 HTTP error
                logger.error(f"HTTP error getting tool result for {tool_call_id}: {e}")
                raise NetworkError(f"Failed to get tool result: {e.response.status_code}") from e

            except Exception as e:
                logger.error(f"Unexpected error getting tool result for {tool_call_id}: {e}")
                raise ExecutionError(f"Failed to get tool result: {str(e)}") from e

            # Wait before next poll
            await asyncio.sleep(poll_interval)

    async def post_custom_event(
        self,
        client_id: str,
        event_name: str,
        event_data: dict[str, Any],
    ) -> dict[str, Any]:
        """Post a custom event to the agent.

        Args:
            client_id: Client/session identifier
            event_name: Name of the event (e.g., "execute-code", "restore")
            event_data: Event payload data

        Returns:
            Response data from the agent

        Raises:
            NetworkError: If request fails
        """
        logger.info(f"Posting custom event '{event_name}' for client {client_id}")

        event = {
            "name": event_name,
            "data": event_data,
        }

        response = await self._post(
            f"{client_id}/events",
            json=event,
        )

        return response.json()

    async def get_checkpoint(self, checkpoint_id: str) -> Optional[bytes]:
        """Get a checkpoint file.

        Args:
            checkpoint_id: Checkpoint identifier (corresponds to tool_call_id)

        Returns:
            Checkpoint file bytes, or None if not found
        """
        logger.info(f"Getting checkpoint {checkpoint_id}")

        try:
            response = await self._get(f"{checkpoint_id}/checkpoint")
            return response.content

        except NetworkError as e:
            logger.error(f"Failed to get checkpoint {checkpoint_id}: {e}")
            return None
