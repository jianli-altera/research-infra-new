from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass

@dataclass
class SessionState:
    """Container for session state.
    
    Tracks both the full conversation (prompt_ids) and the initial training prompt
    (train_prompt_ids) separately, which is critical for response extraction.
    """
    instance_id: str
    run_id: str
    notebook_id: str
    conversation_messages: List[Dict[str, Any]]
    prompt_ids: List[int]  # Full conversation tokens
    train_prompt_ids: List[int]  # Initial prompt tokens only (for response extraction)
    response_mask: List[int]
    response_logprobs: List[float]
    user_turns: int
    assistant_turns: int
    metrics: Dict[str, Any]
    sequence_gen_time: float = 0.0  # Track generation time

class BaseSessionManager(ABC):
    """Abstract base class for managing agent loop sessions."""
    
    @abstractmethod
    async def initialize_session(
        self,
        instance_id: str,
        run_id: str,
        sampling_params: Dict[str, Any],
        **kwargs
    ) -> SessionState:
        """Initialize a new session.
        
        Returns:
            Initial SessionState
        """
        pass
    
    @abstractmethod
    async def run_turn(
        self,
        state: SessionState,
        sampling_params: Dict[str, Any]
    ) -> Tuple[SessionState, bool]:
        """Run a single turn in the session.
        
        Returns:
            Tuple of (updated_state, should_continue)
        """
        pass
    
    @abstractmethod
    def should_truncate(self, state: SessionState) -> bool:
        """Check if truncation is needed.
        
        Args:
            state: Current session state
            
        Returns:
            True if truncation needed
        """
        pass
    
    @abstractmethod
    async def apply_truncation(self, state: SessionState) -> SessionState:
        """Apply truncation to session state.
        
        Args:
            state: Current session state
            
        Returns:
            Updated state after truncation
        """
        pass
    
    @abstractmethod
    def build_output(self, state: SessionState) -> Any:
        """Build output from session state.
        
        Args:
            state: Session state
            
        Returns:
            Output object (e.g., AgentLoopOutput)
        """
        pass
