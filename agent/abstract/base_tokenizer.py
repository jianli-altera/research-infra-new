from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Union

class BaseTokenizer(ABC):
    """Abstract base class for tokenizers and tokenization management.
    
    Design Pattern: ADAPTER/STRATEGY
    ---------------------------------
    This interface adapts different tokenizer libraries to a common API.
    Concrete implementations wrap library-specific tokenizers (verl, HuggingFace, etc.)
    
    Example Implementations:
    - VerlTokenizer: Wraps verl's tokenizer + processor
    - HuggingFaceTokenizer: Wraps transformers.AutoTokenizer
    - TiktokenTokenizer: Wraps tiktoken.Encoding
    
    Usage in Agent:
    ```python
    class ExcelAgent:
        def __init__(self, tokenizer: BaseTokenizer):  # Depends on interface only
            self.tokenizer = tokenizer
    
    # Inject concrete implementation:
    agent = ExcelAgent(tokenizer=VerlTokenizer(verl_tokenizer, verl_processor))
    ```
    """
    
    @abstractmethod
    def encode(
        self,
        text: str,
        add_special_tokens: bool = True,
        **kwargs
    ) -> List[int]:
        """Encode text to token IDs.
        
        Args:
            text: Text to encode
            add_special_tokens: Whether to add special tokens
            
        Returns:
            List of token IDs
        """
        pass
    
    @abstractmethod
    def decode(
        self,
        token_ids: List[int],
        skip_special_tokens: bool = True,
        **kwargs
    ) -> str:
        """Decode token IDs to text.
        
        Args:
            token_ids: Token IDs to decode
            skip_special_tokens: Whether to skip special tokens
            
        Returns:
            Decoded text string
        """
        pass
    
    @abstractmethod
    def apply_chat_template(
        self,
        messages: List[Dict[str, Any]],
        tokenize: bool = True,
        add_generation_prompt: bool = True,
        **kwargs
    ) -> Union[str, List[int]]:
        """Apply chat template to messages.
        
        Args:
            messages: Chat messages
            tokenize: Whether to tokenize
            add_generation_prompt: Whether to add generation prompt
            
        Returns:
            String if tokenize=False, List[int] if tokenize=True
        """
        pass
    
    async def tokenize_messages(
        self,
        messages: List[Dict[str, Any]],
        add_generation_prompt: bool = True,
        **kwargs
    ) -> List[int]:
        """Async tokenize chat messages (convenience method).
        
        Default implementation just calls apply_chat_template synchronously.
        Override for true async behavior.
        
        Args:
            messages: Chat messages to tokenize
            add_generation_prompt: Whether to add generation prompt
            
        Returns:
            List of token IDs
        """
        return self.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=add_generation_prompt,
            **kwargs
        )
    
    @property
    @abstractmethod
    def vocab_size(self) -> int:
        """Get vocabulary size."""
        pass
    
    @property
    @abstractmethod
    def model_max_length(self) -> int:
        """Get maximum model input length."""
        pass
    
    @property
    @abstractmethod
    def special_tokens(self) -> Dict[str, Any]:
        """Get special tokens mapping."""
        pass
    
    # Convenience aliases for common operations
    def encode_text(self, text: str, add_special_tokens: bool = False) -> List[int]:
        """Alias for encode() with different defaults."""
        return self.encode(text, add_special_tokens=add_special_tokens)
    
    def decode_tokens(self, token_ids: List[int], skip_special_tokens: bool = True) -> str:
        """Alias for decode() for clarity."""
        return self.decode(token_ids, skip_special_tokens=skip_special_tokens)