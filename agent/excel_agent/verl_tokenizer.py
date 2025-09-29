"""Verl tokenizer adapter implementation."""

import asyncio
import logging
from functools import lru_cache
from typing import Any, Dict, List, Optional, Union

from agent.abstract import BaseTokenizer

logger = logging.getLogger(__name__)


class VerlTokenizer(BaseTokenizer):
    """Adapter that wraps verl's tokenizer and processor.
    
    This implementation adapts verl's tokenization infrastructure to the
    BaseTokenizer interface. It handles both tokenizer-only and 
    tokenizer+processor cases (for multimodal support).
    
    Key Features:
    - Supports verl's processor for multimodal templates
    - LRU caching for chat template application
    - Async tokenization support via run_in_executor
    
    Corresponds to lines 179-181, 312-316, 505-516, 1584-1623 
    in orchestrator_excel_agent_loop.py
    """
    
    def __init__(
        self,
        tokenizer: Any,  # verl's tokenizer instance
        processor: Optional[Any] = None,  # verl's processor instance
        enable_tokenization_cache: bool = True,
        apply_chat_template_kwargs: Optional[Dict[str, Any]] = None,
        loop: Optional[asyncio.AbstractEventLoop] = None  # For async operations
    ):
        """Initialize Verl tokenizer adapter.
        
        Args:
            tokenizer: verl's tokenizer instance
            processor: verl's processor instance (for multimodal support)
            enable_tokenization_cache: Whether to cache chat template results
            apply_chat_template_kwargs: Extra kwargs for chat template
            loop: Event loop for async operations (auto-detected if None)
        """
        self._tokenizer = tokenizer
        self._processor = processor
        self.enable_tokenization_cache = enable_tokenization_cache
        self.apply_chat_template_kwargs = apply_chat_template_kwargs or {}
        self._loop = loop  # Set by agent if needed
        
        # Set up cached version if enabled
        if self.enable_tokenization_cache:
            self._cached_apply_chat_template = lru_cache(maxsize=1000)(
                self._apply_chat_template_worker
            )
        else:
            self._cached_apply_chat_template = self._apply_chat_template_worker
    
    def encode(
        self,
        text: str,
        add_special_tokens: bool = True,
        **kwargs
    ) -> List[int]:
        """Encode text to token IDs using verl's tokenizer.
        
        Args:
            text: Text to encode
            add_special_tokens: Whether to add special tokens
            
        Returns:
            List of token IDs
        """
        return self._tokenizer.encode(text, add_special_tokens=add_special_tokens, **kwargs)
    
    def decode(
        self,
        token_ids: List[int],
        skip_special_tokens: bool = True,
        **kwargs
    ) -> str:
        """Decode token IDs to text using verl's tokenizer.
        
        Args:
            token_ids: Token IDs to decode
            skip_special_tokens: Whether to skip special tokens
            
        Returns:
            Decoded text
        """
        return self._tokenizer.decode(token_ids, skip_special_tokens=skip_special_tokens, **kwargs)
    
    def apply_chat_template(
        self,
        messages: List[Dict[str, Any]],
        tokenize: bool = True,
        add_generation_prompt: bool = True,
        **kwargs
    ) -> Union[str, List[int]]:
        """Apply chat template using verl's tokenizer/processor.
        
        This uses caching if enabled and converts messages to hashable format.
        
        Corresponds to lines 1584-1623 in orchestrator_excel_agent_loop.py
        
        Args:
            messages: Chat messages
            tokenize: Whether to return token IDs (True) or string (False)
            add_generation_prompt: Whether to add generation prompt
            
        Returns:
            Formatted prompt as string or token IDs
        """
        # Merge kwargs
        merged_kwargs = {**self.apply_chat_template_kwargs, **kwargs}
        
        # Use cached version if caching enabled
        if self.enable_tokenization_cache and tokenize:
            # Convert to hashable format for caching
            messages_tuple = tuple(
                (msg.get("role"), msg.get("content")) for msg in messages
            )
            kwargs_tuple = tuple(sorted(merged_kwargs.items()))
            
            # Get cached prompt text
            prompt_text = self._cached_apply_chat_template(
                messages_tuple,
                kwargs_tuple
            )
            
            # Tokenize if requested
            if tokenize:
                return self._tokenizer.encode(prompt_text)
            return prompt_text
        else:
            # Direct application without caching
            if self._processor is not None:
                # Use processor for multimodal support
                result = self._processor.apply_chat_template(
                    messages,
                    tokenize=tokenize,
                    add_generation_prompt=add_generation_prompt,
                    **merged_kwargs
                )
            else:
                # Use tokenizer directly
                result = self._tokenizer.apply_chat_template(
                    messages,
                    tokenize=tokenize,
                    add_generation_prompt=add_generation_prompt,
                    **merged_kwargs
                )
            
            return result
    
    async def tokenize_messages(
        self,
        messages: List[Dict[str, Any]],
        add_generation_prompt: bool = True,
        **kwargs
    ) -> List[int]:
        """Async tokenize chat messages using verl's infrastructure.
        
        Corresponds to _tokenize_chat, lines 1584-1623 in orchestrator_excel_agent_loop.py
        
        Args:
            messages: Chat messages to tokenize
            add_generation_prompt: Whether to add generation prompt
            
        Returns:
            List of token IDs
        """
        # Get event loop
        loop = self._loop or asyncio.get_event_loop()
        
        # If we have processor, handle multimodal case
        if self._processor is not None:
            # Run in executor to avoid blocking
            raw_prompt = await loop.run_in_executor(
                None,
                lambda: self._processor.apply_chat_template(
                    messages,
                    add_generation_prompt=add_generation_prompt,
                    tokenize=False,
                    **self.apply_chat_template_kwargs,
                ),
            )
            # Tokenize the raw prompt
            tokens = await loop.run_in_executor(
                None,
                lambda: self._tokenizer.encode(raw_prompt)
            )
            return tokens
        else:
            # Tokenizer-only case
            return await loop.run_in_executor(
                None,
                lambda: self._tokenizer.apply_chat_template(
                    messages,
                    add_generation_prompt=add_generation_prompt,
                    tokenize=True,
                    **self.apply_chat_template_kwargs,
                ),
            )
    
    def _apply_chat_template_worker(
        self,
        messages_tuple: tuple,
        processor_kwargs_tuple: tuple
    ) -> str:
        """Worker function for cached chat template application.
        
        Corresponds to lines 506-516 in orchestrator_excel_agent_loop.py
        
        Args:
            messages_tuple: Hashable representation of messages
            processor_kwargs_tuple: Hashable representation of kwargs
            
        Returns:
            Formatted prompt text (not tokenized)
        """
        # Convert back from tuples (since lru_cache needs hashable arguments)
        messages = [{"role": role, "content": content} for role, content in messages_tuple]
        processor_kwargs = dict(processor_kwargs_tuple)
        
        if self._processor is not None:
            return self._processor.apply_chat_template(
                messages,
                add_generation_prompt=True,
                tokenize=False,
                **processor_kwargs,
            )
        else:
            return self._tokenizer.apply_chat_template(
                messages,
                add_generation_prompt=True,
                tokenize=False,
                **processor_kwargs,
            )
    
    @property
    def vocab_size(self) -> int:
        """Get vocabulary size from verl tokenizer."""
        return self._tokenizer.vocab_size
    
    @property
    def model_max_length(self) -> int:
        """Get maximum model input length from verl tokenizer."""
        if hasattr(self._tokenizer, 'model_max_length'):
            return self._tokenizer.model_max_length
        return 2048  # Default fallback
    
    @property
    def special_tokens(self) -> Dict[str, Any]:
        """Get special tokens mapping from verl tokenizer."""
        if hasattr(self._tokenizer, 'special_tokens_map'):
            return self._tokenizer.special_tokens_map
        return {}
