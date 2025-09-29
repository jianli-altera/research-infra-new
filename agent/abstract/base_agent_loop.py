"""Abstract base class for agent loops.

An agent loop orchestrates interaction between an LLM and environments/tools.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List


class BaseAgentLoop(ABC):
    """Abstract base class for agent loops.
    
    STRATEGY PATTERN: Different implementations handle different interaction patterns.
    
    This is a minimal interface - actual implementations will inherit from verl's
    AgentLoopBase which provides additional infrastructure.
    
    Responsibilities:
    - Orchestrate LLM generation
    - Handle tool/environment interactions
    - Manage conversation state
    - Track metrics
    
    Examples:
    - SingleTurnAgentLoop: Simple prompt-response
    - MultiTurnAgentLoop: Conversational interaction
    - ToolUsingAgentLoop: Function calling / tool use
    - CodeExecutionAgentLoop: Code generation and execution
    - InteractiveNotebookAgentLoop: Jupyter-style interaction
    """
    
    @abstractmethod
    async def run(self, sampling_params: Dict[str, Any], **kwargs) -> List[Any]:
        """Run the agent loop.
        
        Args:
            sampling_params: LLM sampling parameters (temperature, top_p, etc.)
            **kwargs: Additional parameters from dataset
            
        Returns:
            List of AgentLoopOutput objects
        """
        pass
    
    @classmethod
    @abstractmethod
    def init_class(cls, config: Any, tokenizer: Any, processor: Any, **kwargs) -> None:
        """Class-level initialization (called once per class).
        
        Args:
            config: Configuration object
            tokenizer: Tokenizer instance
            processor: Processor instance for multimodal
            **kwargs: Additional configuration
        """
        pass
    
    @abstractmethod
    def get_max_turns(self) -> int:
        """Get maximum number of conversation turns.
        
        Returns:
            Maximum turns
        """
        pass
    
    @abstractmethod
    def supports_multimodal(self) -> bool:
        """Check if this loop supports multimodal inputs.
        
        Returns:
            True if multimodal supported
        """
        pass
