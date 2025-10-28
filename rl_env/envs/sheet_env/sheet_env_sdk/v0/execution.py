"""Code execution operations for SpreadsheetEnv."""

import logging
import uuid
from typing import Optional

from sheet_env_sdk.models import ClientToolResult
from sheet_env_sdk.exceptions import ExecutionError

logger = logging.getLogger(__name__)


class ExecutionMixin:
    """Mixin providing code execution methods."""

    async def execute_code(
        self,
        code: str,
        description: str = "Execute code",
        timeout: int = 300,
    ) -> ClientToolResult:
        """Execute JavaScript code on the spreadsheet and wait for result.

        This method never raises exceptions - it returns error results instead.
        For non-blocking execution, use submit_code() directly.

        Args:
            code: JavaScript code (must define async execute() function)
            description: Optional description
            timeout: Maximum time to wait for result in seconds

        Returns:
            ClientToolResult with execution results (never raises exceptions)
        """
        # Generate tool_call_id and track it
        tool_call_id = f"call_code_{uuid.uuid4().hex[:16]}"
        self._tool_call_sequence.append(tool_call_id)

        # Use agent_client.execute_code to maintain same API contract
        return await self.agent_client.execute_code(
            code=code,
            tool_call_id=tool_call_id,
            session_id=self.session_id,
            description=description,
            timeout=timeout,
        )

    async def submit_code(
        self,
        code: str,
        description: str = "Execute code",
    ) -> str:
        """Submit JavaScript code for execution without waiting (non-blocking).

        This is the recommended API for non-blocking execution. Use get_result()
        to poll for the result when ready.

        Args:
            code: JavaScript code (must define async execute() function)
            description: Optional description

        Returns:
            tool_call_id (str) - use with get_result() to poll for completion

        Raises:
            NetworkError: If request fails
        """
        tool_call_id = f"call_code_{uuid.uuid4().hex[:16]}"
        self._tool_call_sequence.append(tool_call_id)

        await self.agent_client.submit_code(
            code=code,
            tool_call_id=tool_call_id,
            session_id=self.session_id,
            description=description,
        )

        return tool_call_id

    async def get_result(
        self,
        tool_call_id: str,
        timeout: int = 300,
    ) -> ClientToolResult:
        """Get the result of a previously submitted execution.

        Use this after submit_code() to poll for results.

        Args:
            tool_call_id: Tool call identifier returned from submit_code()
            timeout: Maximum time to wait for result in seconds

        Returns:
            ClientToolResult with execution results

        Raises:
            TimeoutError: If polling times out
            ExecutionError: If execution fails
            NetworkError: If network error occurs
        """
        return await self.agent_client.get_result(
            tool_call_id=tool_call_id,
            timeout=timeout,
        )

    async def get_workbook_summary(self) -> str:
        """Get a summary of the current workbook state.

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
        self._tool_call_sequence.append(tool_call_id)

        result = await self.agent_client.execute_code(
            code=code,
            tool_call_id=tool_call_id,
            session_id=self.session_id,
            description="Get workbook summary",
        )

        if not result.is_success:
            return "Error Fetching Workbook Summary"

        # Try to get logs
        logs = result.content.logs
        return logs[0] if logs else "No summary available"

    async def restore_checkpoint(
        self,
        checkpoint_id: str,
        timeout: int = 300,
    ) -> ClientToolResult:
        """Restore a checkpoint and wait for result.

        This method never raises exceptions - it returns error results instead.

        Args:
            checkpoint_id: Checkpoint identifier (previous tool_call_id)
            timeout: Maximum time to wait for result in seconds

        Returns:
            ClientToolResult with restore status (never raises exceptions)
        """
        tool_call_id = f"call_cpkt_{uuid.uuid4().hex[:16]}"
        self._tool_call_sequence.append(tool_call_id)

        # Post restore event and wait for result
        return await self.agent_client.restore_checkpoint(
            tool_call_id=tool_call_id,
            checkpoint_id=checkpoint_id,
            session_id=self.session_id,
            timeout=timeout,
        )

    async def get_checkpoint(self, checkpoint_id: Optional[str] = None) -> Optional[bytes]:
        """Get a checkpoint file.

        Args:
            checkpoint_id: Checkpoint identifier (tool_call_id).
                          For SpreadJS: pass None to get current state.
                          For Excel: must provide checkpoint_id.

        Returns:
            Checkpoint file bytes, or None if not available
        """
        if self.spreadsheet_type == "excel":
            if not checkpoint_id:
                raise ExecutionError(
                    "checkpoint_id is required for Excel sessions"
                )
            return await self.agent_client.get_checkpoint(checkpoint_id)
        else:
            # SpreadJS: get current state from session
            return await self.session_client.get_checkpoint(
                self.session_id,
                use_proxy=self.use_proxy,
            )
