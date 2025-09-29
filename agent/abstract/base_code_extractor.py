from abc import ABC, abstractmethod
from typing import List, Optional

class BaseCodeExtractor(ABC):
    """Abstract base class for extracting code from model responses."""
    
    @abstractmethod
    def extract_code_blocks(self, response: str) -> List[str]:
        """Extract code blocks from model response.
        
        Args:
            response: Model response text
            
        Returns:
            List of extracted code blocks
        """
        pass
    
    @abstractmethod
    def validate_code_block(self, code: str) -> bool:
        """Validate if a code block is syntactically valid.
        
        Args:
            code: Code block to validate
            
        Returns:
            True if valid, False otherwise
        """
        pass
    
    @property
    @abstractmethod
    def supported_patterns(self) -> List[str]:
        """Get list of supported code block patterns."""
        pass
    
    def fix_common_issues(self, code: str) -> str:
        """Fix common issues in extracted code.
        
        Args:
            code: Code block to fix
            
        Returns:
            Fixed code block
        """
        return code  # Default implementation does nothing
