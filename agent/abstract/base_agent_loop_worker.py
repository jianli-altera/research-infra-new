"""Abstract base class for agent loop workers.

Workers execute agent loops on batches of data in parallel.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict


class BaseAgentLoopWorker(ABC):
    """Abstract base class for agent loop workers.
    
    STRATEGY PATTERN: Different implementations handle different execution strategies.
    
    Responsibilities:
    - Execute agent loops on data batches
    - Manage tokenization and padding
    - Handle multimodal inputs
    - Aggregate outputs
    
    Could be replaced with:
    - RayAgentLoopWorker: Distributed execution via Ray
    - LocalAgentLoopWorker: Local sequential execution
    - GPUAgentLoopWorker: GPU-accelerated execution
    - AsyncAgentLoopWorker: Async parallel execution
    """
    
    @abstractmethod
    async def generate_sequences(self, batch: Any) -> Any:
        """Generate sequences from agent loop.
        
        Args:
            batch: Input batch (DataProto or similar)
            
        Returns:
            Output batch with:
            - prompts: Prompt token IDs
            - responses: Response token IDs
            - response_mask: Mask for LLM-generated vs tool tokens
            - input_ids: Full sequence
            - attention_mask: Attention mask
            - position_ids: Position IDs
        """
        pass
    
    @abstractmethod
    def get_worker_id(self) -> int:
        """Get the worker's unique identifier.
        
        Returns:
            Worker ID
        """
        pass
    
    @abstractmethod
    def get_config(self) -> Any:
        """Get the worker's configuration.
        
        Returns:
            Configuration object
        """
        pass
