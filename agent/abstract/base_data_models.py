"""Base data models for agent loops.

These models define the structure of inputs and outputs for agent loops.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class BaseAgentLoopMetrics(BaseModel):
    """Base metrics for agent loop performance.
    
    Subclasses can extend this with additional metrics.
    """
    generate_sequences: float = 0.0
    """Time spent generating sequences."""
    
    tool_calls: float = 0.0
    """Time spent executing tools."""


class BaseAgentLoopOutput(BaseModel):
    """Base output structure for agent loops.
    
    This defines the minimum information needed from an agent loop execution.
    Implementations can extend this with additional fields.
    """
    prompt_ids: List[int]
    """Prompt token IDs."""
    
    response_ids: List[int]
    """Response token IDs (LLM + tool tokens)."""
    
    response_mask: List[int]
    """Response mask: 1 for LLM tokens, 0 for tool/padding tokens."""
    
    response_logprobs: Optional[List[float]] = None
    """Log probabilities for response tokens."""
    
    multi_modal_data: Optional[Dict[str, Any]] = None
    """Multi-modal data (images, videos, etc.)."""
    
    reward_score: Optional[float] = None
    """Reward score for this trajectory."""
    
    num_turns: int = 0
    """Number of conversation turns."""
    
    metrics: BaseAgentLoopMetrics = BaseAgentLoopMetrics()
    """Performance metrics."""
    
    extra_fields: Optional[Dict[str, Any]] = None
    """Additional data (conversation messages, metadata, etc.)."""


class BaseInternalAgentLoopOutput(BaseAgentLoopOutput):
    """Internal output with padded tensors for batch processing.
    
    This extends the base output with tensor representations needed
    for efficient batch processing in training.
    """
    model_config = ConfigDict(arbitrary_types_allowed=True)
    
    # Override with tensor types
    prompt_ids: Any  # torch.Tensor
    """Padded prompt token IDs."""
    
    response_ids: Any  # torch.Tensor
    """Padded response token IDs."""
    
    input_ids: Any  # torch.Tensor
    """Padded full sequence (prompt + response)."""
    
    position_ids: Any  # torch.Tensor
    """Padded position IDs."""
    
    response_mask: Any  # torch.Tensor
    """Padded response mask."""
    
    attention_mask: Any  # torch.Tensor
    """Padded attention mask."""
    
    response_logprobs: Optional[Any] = None  # torch.Tensor
    """Padded log probabilities."""
    
    multi_modal_inputs: Optional[Dict[str, Any]] = None
    """Processed multi-modal inputs (pixel_values, etc.)."""
    
    original_input_index: int = 0
    """Index of original input that generated this output."""
