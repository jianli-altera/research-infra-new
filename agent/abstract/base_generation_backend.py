from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Tuple

class BaseGenerationOutput:
    """Container for generation output."""
    def __init__(self, token_ids: List[int], log_probs: Optional[List[float]] = None):
        self.token_ids = token_ids
        self.log_probs = log_probs

class BaseGenerationBackend(ABC):
    """Abstract base class for text generation backends."""
    
    @abstractmethod
    async def generate(
        self,
        messages: List[Dict[str, Any]],
        sampling_params: Dict[str, Any],
        request_id: str,
        **kwargs
    ) -> BaseGenerationOutput:
        """Generate text from messages.
        
        Args:
            messages: Chat messages
            sampling_params: Sampling parameters
            request_id: Request ID for tracking
            
        Returns:
            BaseGenerationOutput with token_ids and optional log_probs
        """
        pass
    
    @property
    @abstractmethod
    def backend_type(self) -> str:
        """Get the backend type identifier."""
        pass
    
    @property
    @abstractmethod
    def is_available(self) -> bool:
        """Check if this backend is available/configured."""
        pass
