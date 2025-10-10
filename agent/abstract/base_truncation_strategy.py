from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional

class BaseTruncationStrategy(ABC):
    """Abstract base class for conversation truncation strategies."""
    
    @abstractmethod
    async def truncate(
        self,
        messages: List[Dict[str, Any]],
        max_tokens: int,
        **kwargs
    ) -> List[Dict[str, Any]]:
        """Truncate conversation messages to fit within token limit.
        
        Args:
            messages: Conversation messages to truncate
            max_tokens: Maximum token limit
            
        Returns:
            Truncated messages
        """
        pass
    
    @abstractmethod
    def estimate_tokens(self, messages: List[Dict[str, Any]]) -> int:
        """Estimate token count for messages.
        
        Args:
            messages: Messages to estimate
            
        Returns:
            Estimated token count
        """
        pass
    
    @property
    @abstractmethod
    def strategy_name(self) -> str:
        """Get the strategy name identifier."""
        pass
    
    @property
    @abstractmethod
    def supports_multimodal(self) -> bool:
        """Check if strategy supports multimodal messages."""
        pass
