from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, Tuple

class ExecutionResult:
    """Container for code execution result."""
    def __init__(
        self,
        success: bool,
        stdout: str = "",
        stderr: str = "",
        error: Optional[str] = None,
        terminated: bool = False,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.success = success
        self.stdout = stdout
        self.stderr = stderr
        self.error = error
        self.terminated = terminated
        self.metadata = metadata or {}

class BaseExecutionManager(ABC):
    """Abstract base class for code execution management."""
    
    @abstractmethod
    async def execute_code(
        self,
        code: str,
        context: Dict[str, Any],
        **kwargs
    ) -> ExecutionResult:
        """Execute a code block.
        
        Args:
            code: Code to execute
            context: Execution context (instance_id, run_id, etc.)
            
        Returns:
            ExecutionResult
        """
        pass
    
    @abstractmethod
    def extract_code_output(self, result: ExecutionResult) -> str:
        """Extract meaningful output from execution result.
        
        Args:
            result: Execution result
            
        Returns:
            Output text for conversation
        """
        pass
    
    @abstractmethod
    def should_terminate(self, result: ExecutionResult) -> bool:
        """Check if execution should terminate the loop.
        
        Args:
            result: Execution result
            
        Returns:
            True if loop should terminate
        """
        pass
    
    @abstractmethod
    def is_completion_signal(self, result: ExecutionResult) -> bool:
        """Check if result indicates task completion.
        
        Args:
            result: Execution result
            
        Returns:
            True if task is complete
        """
        pass
    
    @property
    @abstractmethod
    def max_retries(self) -> int:
        """Get maximum execution retries."""
        pass
