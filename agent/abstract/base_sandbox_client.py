from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, Tuple

class BaseSandboxClient(ABC):
    """Abstract base class for sandbox/environment clients."""
    
    @abstractmethod
    async def initialize_sandbox(
        self,
        instance_id: str,
        run_id: str,
        notebook_id: str,
        dataset_name: str,
        **kwargs
    ) -> Tuple[str, Optional[str], Optional[str]]:
        """Initialize a sandbox environment.
        
        Returns:
            Tuple of (sandbox_id, first_cell_code, first_cell_output)
        """
        pass
    
    @abstractmethod
    async def execute_code(
        self,
        instance_id: str,
        run_id: str,
        notebook_id: str,
        code: str,
        **kwargs
    ) -> Dict[str, Any]:
        """Execute code in the sandbox.
        
        Returns:
            Execution result dict with keys: success, stdout, stderr, error, terminated
        """
        pass
    
    @abstractmethod
    async def terminate_sandbox(
        self,
        instance_id: str,
        run_id: str,
        **kwargs
    ) -> Tuple[str, Dict[str, Any]]:
        """Terminate sandbox and get results.
        
        Returns:
            Tuple of (solution/output_path, metadata)
        """
        pass
