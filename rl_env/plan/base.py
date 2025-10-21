"""
Protocol definitions for rl_env environments.

This module defines the interface that all environment implementations
must follow, making it clear to AI agents what methods are available
and what they do.

Design Principles:
1. Protocol (not ABC) - allows structural subtyping
2. Full type hints - agents know exactly what to pass/expect
3. Comprehensive docstrings with examples
4. Clear separation of concerns

Usage:
    from rl_env.base import Environment
    from typing import TYPE_CHECKING

    def agent_task(env: Environment):
        # Type checker knows env has these methods
        await env.setup()
        result = await env.execute_code("...")
        await env.teardown()

AI Agent Pattern:
    # Agents should generate code using the protocol
    from rl_env.base import Environment

    async def my_workflow(env: Environment, code: str) -> float:
        \"\"\"Generic workflow that works with any environment.\"\"\"
        await env.setup()
        try:
            result = await env.execute_code(code)
            return result["score"]
        finally:
            await env.teardown()
"""

from typing import Protocol, Dict, Any, List, Optional, runtime_checkable
from typing_extensions import TypedDict


# ============================================================================
# Type Definitions
# ============================================================================

class ClientToolResult(TypedDict):
    """
    Result from tool/code execution.

    Attributes:
        content: Main result content with status, logs, details
        artifact: Optional additional metadata

    Example:
        >>> result: ClientToolResult = await env.execute_code(code)
        >>> print(result["content"]["status"])  # "success" or "error"
        >>> print(result["content"]["logs"])    # Console output
        >>> print(result["content"]["details"]) # Return value
    """
    content: Dict[str, Any]  # {status: str, logs: str, details: str}
    artifact: Optional[Dict[str, Any]]


class TaskDefinition(TypedDict):
    """
    Benchmark task definition.

    Attributes:
        user_query: Task description
        initial_file: GCS path to input spreadsheet
        file_uploads: Additional reference files
        tags: Classification tags (e.g., ["accuracy", "calculation"])

    Example:
        >>> env, task_def = await SpreadsheetEnv.from_task("Task_3")
        >>> print(task_def["user_query"])
        "Calculate monthly sales totals"
    """
    user_query: str
    initial_file: str
    file_uploads: List[str]
    tags: List[str]


class VerificationResult(TypedDict):
    """
    Result from output verification.

    Attributes:
        success: Whether verification completed successfully
        score: Score from 0.0 to 10.0
        verification_type: Type of verification used
        annotated_file: Path to comparison file (if generated)
        reasoning: AI explanation of score (if requested)

    Example:
        >>> verification = await env.verify_with_bytes("Task_3", output_bytes)
        >>> print(f"Score: {verification['score']:.1f}/10.0")
        Score: 9.5/10.0
    """
    success: bool
    score: float
    verification_type: str
    annotated_file: Optional[str]
    reasoning: Optional[str]


# ============================================================================
# Protocol Definitions
# ============================================================================

@runtime_checkable
class Environment(Protocol):
    """
    Protocol for spreadsheet environment implementations.

    All environments (sheet_env, orchestrator_env) must implement this
    interface to ensure consistent API for AI agents.

    Required Methods:
        - setup(): Initialize session
        - execute_code(): Run code on spreadsheet
        - get_checkpoint(): Download spreadsheet state
        - restore_checkpoint(): Restore to previous state
        - verify_with_bytes(): Verify output against golden file
        - teardown(): Cleanup resources

    Optional Methods:
        - reset_session(): Reset to initial state
        - get_workbook_summary(): Get current workbook info

    Example:
        >>> # Any environment that implements this protocol
        >>> env: Environment = SpreadsheetEnv(...)
        >>> await env.setup()
        >>> result = await env.execute_code("async function execute() { ... }")
        >>> await env.teardown()
    """

    # -------------------------------------------------------------------------
    # Core Lifecycle Methods
    # -------------------------------------------------------------------------

    async def setup(
        self,
        timeout_seconds: int = 120,
        **kwargs
    ) -> bool:
        """
        Initialize environment and wait for readiness.

        Args:
            timeout_seconds: Maximum time to wait for setup
            **kwargs: Environment-specific options

        Returns:
            True if setup successful, False if timed out

        Raises:
            ConfigurationError: If configuration is invalid
            ServiceUnavailableError: If external service is down

        Example:
            >>> env = SpreadsheetEnv(initial_file_path="input.xlsx")
            >>> success = await env.setup(timeout_seconds=120)
            >>> if not success:
            ...     raise TimeoutError("Setup took too long")
        """
        ...

    async def teardown(self) -> None:
        """
        Cleanup environment and release resources.

        Always call this in a finally block to ensure cleanup,
        even if other operations fail.

        Example:
            >>> env = SpreadsheetEnv(...)
            >>> await env.setup()
            >>> try:
            ...     result = await env.execute_code(code)
            ... finally:
            ...     await env.teardown()  # Always cleanup
        """
        ...

    # -------------------------------------------------------------------------
    # Code Execution
    # -------------------------------------------------------------------------

    async def execute_code(
        self,
        code: str,
        description: Optional[str] = None,
    ) -> ClientToolResult:
        """
        Execute code on spreadsheet.

        Args:
            code: Code to execute (JavaScript for sheet_env, Python for orchestrator_env)
            description: Human-readable description of what code does

        Returns:
            ClientToolResult with status, logs, and details

        Raises:
            InvalidCodeError: If code has syntax errors
            ExecutionTimeoutError: If execution exceeds timeout
            VMCrashError: If execution environment crashes
            NetworkError: If communication fails

        Example:
            >>> code = '''
            ... async function execute() {
            ...     const sheet = context.workbook.worksheets.getActiveWorksheet();
            ...     sheet.getRange("A1").values = [["Hello"]];
            ...     return "Success";
            ... }
            ... '''
            >>> result = await env.execute_code(code, description="Write to A1")
            >>> if result["content"]["status"] == "success":
            ...     print(result["content"]["details"])  # "Success"
            ... else:
            ...     print(result["content"]["logs"])  # Error details
        """
        ...

    # -------------------------------------------------------------------------
    # Checkpoint Management
    # -------------------------------------------------------------------------

    @property
    def tool_call_sequence(self) -> List[str]:
        """
        Get list of checkpoint IDs in execution order.

        Each successful code execution creates a checkpoint.
        Use these IDs with get_checkpoint() or restore_checkpoint().

        Returns:
            List of checkpoint IDs (oldest to newest)

        Example:
            >>> await env.execute_code(code1)  # Creates checkpoint 0
            >>> await env.execute_code(code2)  # Creates checkpoint 1
            >>> print(env.tool_call_sequence)
            ['call_code_abc123', 'call_code_def456']
            >>>
            >>> # Get latest output
            >>> latest = env.tool_call_sequence[-1]
            >>> output_bytes = await env.get_checkpoint(latest)
        """
        ...

    async def get_checkpoint(
        self,
        checkpoint_id: str,
    ) -> bytes:
        """
        Download spreadsheet state from checkpoint.

        Args:
            checkpoint_id: Checkpoint ID from tool_call_sequence

        Returns:
            Excel file bytes (XLSX format)

        Raises:
            CheckpointNotFoundError: If checkpoint doesn't exist
            NetworkError: If download fails

        Example:
            >>> # Execute code
            >>> result = await env.execute_code(code)
            >>>
            >>> # Get output
            >>> checkpoint_id = env.tool_call_sequence[-1]
            >>> output_bytes = await env.get_checkpoint(checkpoint_id)
            >>>
            >>> # Save to file
            >>> with open("output.xlsx", "wb") as f:
            ...     f.write(output_bytes)
        """
        ...

    async def restore_checkpoint(
        self,
        checkpoint_id: str,
    ) -> ClientToolResult:
        """
        Restore spreadsheet to earlier checkpoint.

        Use this for:
        - Testing different approaches
        - Recovering from errors
        - A/B testing solutions

        Args:
            checkpoint_id: Checkpoint ID to restore to

        Returns:
            ClientToolResult with restore status

        Raises:
            CheckpointNotFoundError: If checkpoint doesn't exist

        Example:
            >>> # Execute multiple operations
            >>> await env.execute_code(code1)  # checkpoint 0
            >>> await env.execute_code(code2)  # checkpoint 1
            >>> await env.execute_code(code3)  # checkpoint 2
            >>>
            >>> # Restore to checkpoint 0
            >>> checkpoint_0 = env.tool_call_sequence[0]
            >>> await env.restore_checkpoint(checkpoint_0)
            >>>
            >>> # Continue from checkpoint 0
            >>> await env.execute_code(code4)  # checkpoint 3 (branches from 0)
        """
        ...

    # -------------------------------------------------------------------------
    # Verification
    # -------------------------------------------------------------------------

    async def verify_with_bytes(
        self,
        task_id: str,
        file_bytes: bytes,
        benchmark_id: Optional[str] = None,
        summarize: bool = False,
        annotate_file_path: Optional[str] = None,
    ) -> VerificationResult:
        """
        Verify output against golden file.

        Args:
            task_id: Task identifier
            file_bytes: Output file to verify
            benchmark_id: Benchmark run ID (optional)
            summarize: Include AI-generated explanation
            annotate_file_path: Save comparison file to this path

        Returns:
            VerificationResult with score and details

        Raises:
            ResourceNotFoundError: If task doesn't exist
            VerificationServiceError: If verification service unavailable

        Example:
            >>> # Execute solution
            >>> result = await env.execute_code(solution_code)
            >>>
            >>> # Get output
            >>> checkpoint_id = env.tool_call_sequence[-1]
            >>> output_bytes = await env.get_checkpoint(checkpoint_id)
            >>>
            >>> # Verify
            >>> verification = await env.verify_with_bytes(
            ...     task_id="Task_3",
            ...     file_bytes=output_bytes,
            ...     summarize=True
            ... )
            >>>
            >>> print(f"Score: {verification['score']:.1f}/10.0")
            >>> if verification.get('reasoning'):
            ...     print(f"Reason: {verification['reasoning']}")
        """
        ...


@runtime_checkable
class SessionFactory(Protocol):
    """
    Protocol for environment factory methods.

    Environments should provide a factory method to create instances
    from task definitions.

    Example:
        >>> # Factory creates and configures environment
        >>> env, task_def = await SpreadsheetEnv.from_task("Task_3")
        >>> print(task_def["user_query"])
        >>> await env.setup()
    """

    @classmethod
    async def from_task(
        cls,
        task_id: str,
        **options
    ) -> tuple[Any, TaskDefinition]:
        """
        Create environment from task definition.

        Args:
            task_id: Task identifier (e.g., "Task_3")
            **options: Additional environment options

        Returns:
            Tuple of (environment instance, task definition)

        Raises:
            ResourceNotFoundError: If task doesn't exist
            ConfigurationError: If configuration invalid

        Example:
            >>> env, task_def = await SpreadsheetEnv.from_task(
            ...     "Task_3",
            ...     timeout_seconds=60
            ... )
            >>> print(task_def["user_query"])
            >>> await env.setup()
        """
        ...


# ============================================================================
# Helpers
# ============================================================================

def is_environment(obj: Any) -> bool:
    """
    Check if object implements Environment protocol.

    Args:
        obj: Object to check

    Returns:
        True if object implements Environment protocol

    Example:
        >>> env = SpreadsheetEnv(...)
        >>> assert is_environment(env)
        >>>
        >>> # AI agents can check at runtime
        >>> if is_environment(env):
        ...     await env.setup()
    """
    return isinstance(obj, Environment)


# Export all
__all__ = [
    # Types
    "ClientToolResult",
    "TaskDefinition",
    "VerificationResult",

    # Protocols
    "Environment",
    "SessionFactory",

    # Helpers
    "is_environment",
]
