"""Abstract base class for LLM server management.

This defines the interface for managing multiple LLM servers with load balancing
and sticky sessions.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class BaseLLMServerManager(ABC):
    """Abstract base class for LLM server management.
    
    ADAPTER PATTERN: Different implementations adapt different LLM serving backends.
    
    Responsibilities:
    - Load balancing across multiple servers
    - Sticky sessions for prefix caching
    - Request routing
    
    Could be replaced with:
    - VLLMServerManager: Manages vLLM servers
    - TGIServerManager: Manages Text Generation Inference servers
    - OpenAIServerManager: Routes to OpenAI API
    - LocalModelManager: Manages local model inference
    """
    
    @abstractmethod
    async def generate(
        self,
        request_id: str,
        *,
        prompt_ids: List[int],
        sampling_params: Dict[str, Any],
        image_data: Optional[Any] = None,
    ) -> Any:
        """Generate tokens from prompt ids.
        
        Args:
            request_id: Request ID for sticky session routing
            prompt_ids: List of prompt token IDs
            sampling_params: Sampling parameters (temperature, top_p, etc.)
            image_data: Optional image data for multimodal generation
            
        Returns:
            Generation output (TokenOutput or similar)
        """
        pass
    
    @abstractmethod
    def get_server_count(self) -> int:
        """Get the number of managed servers.
        
        Returns:
            Number of servers
        """
        pass
    
    @abstractmethod
    def get_server_addresses(self) -> List[str]:
        """Get addresses of all managed servers.
        
        Returns:
            List of server addresses
        """
        pass
