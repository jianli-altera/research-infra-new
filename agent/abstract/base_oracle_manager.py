from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional

class BaseOracleManager(ABC):
    """Abstract base class for managing oracle/ground-truth data."""
    
    @abstractmethod
    def load_oracle_messages(self, instance_id: str) -> None:
        """Load oracle messages for a specific instance."""
        pass
    
    @abstractmethod
    def get_next_assistant_message(self) -> Optional[Dict[str, Any]]:
        """Get the next assistant message from oracle data.
        
        Returns:
            Message dict with 'role' and 'content' keys, or None if exhausted
        """
        pass
    
    @abstractmethod
    def get_next_user_message(self) -> Optional[str]:
        """Get the next user message from oracle data.
        
        Returns:
            User message content string, or None if exhausted
        """
        pass
    
    @abstractmethod
    def extract_solution(self) -> str:
        """Extract the solution/ground-truth from oracle data.
        
        Returns:
            Solution content (e.g., patch, file path, etc.)
        """
        pass
    
    @property
    @abstractmethod
    def is_loaded(self) -> bool:
        """Check if oracle data is loaded."""
        pass
    
    @property
    @abstractmethod
    def message_count(self) -> int:
        """Get total number of oracle messages."""
        pass
