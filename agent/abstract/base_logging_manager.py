from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from pathlib import Path

class BaseLoggingManager(ABC):
    """Abstract base class for centralized logging management."""
    
    @abstractmethod
    def log_llm_interaction(
        self,
        messages: List[Dict[str, Any]],
        output: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log LLM interaction.
        
        Args:
            messages: Input messages to LLM
            output: LLM output text
            metadata: Optional metadata to log
        """
        pass
    
    @abstractmethod
    def log_tokenization(
        self,
        messages: List[Dict[str, Any]],
        token_ids: List[int],
        context: str,
        instance_id: str = "",
        run_id: str = ""
    ) -> None:
        """Log tokenization details.
        
        Args:
            messages: Original messages
            token_ids: Tokenized IDs
            context: Context string (e.g., "GENERATION")
            instance_id: Instance identifier
            run_id: Run identifier
        """
        pass
    
    @abstractmethod
    def log_to_volume(
        self,
        content: str,
        log_path: Optional[Path] = None
    ) -> None:
        """Log content to persistent volume.
        
        Args:
            content: Content to log
            log_path: Optional specific path
        """
        pass
    
    @abstractmethod
    def log_execution_result(
        self,
        code: str,
        result: Dict[str, Any],
        instance_id: str
    ) -> None:
        """Log code execution result.
        
        Args:
            code: Executed code
            result: Execution result
            instance_id: Instance identifier
        """
        pass
    
    @property
    @abstractmethod
    def log_directory(self) -> Path:
        """Get the base logging directory."""
        pass
