"""Abstract base class for agent loop managers.

Managers coordinate multiple workers and aggregate their outputs.
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List


class BaseAgentLoopManager(ABC):
    """Abstract base class for agent loop managers.
    
    STRATEGY PATTERN: Different implementations handle different coordination strategies.
    
    Responsibilities:
    - Coordinate multiple workers
    - Distribute batches across workers
    - Aggregate worker outputs
    - Collect and log metrics
    - Manage LLM servers
    
    Could be replaced with:
    - RayAgentLoopManager: Distributed coordination via Ray
    - LocalAgentLoopManager: Local sequential coordination
    - KubernetesAgentLoopManager: Kubernetes-based coordination
    - MPIAgentLoopManager: MPI-based distributed coordination
    """
    
    @abstractmethod
    def generate_sequences(self, prompts: Any) -> Any:
        """Generate sequences by distributing work across workers.
        
        Args:
            prompts: Input batch
            
        Returns:
            Aggregated output batch
        """
        pass
    
    @abstractmethod
    def get_worker_count(self) -> int:
        """Get the number of workers.
        
        Returns:
            Number of workers
        """
        pass
    
    @abstractmethod
    def get_output_directory(self) -> Path:
        """Get the output directory for saving results.
        
        Returns:
            Path to output directory
        """
        pass
    
    @abstractmethod
    def wake_up(self) -> None:
        """Wake up all managed resources (servers, workers, etc.)."""
        pass
    
    @abstractmethod
    def sleep(self) -> None:
        """Put all managed resources to sleep to free resources."""
        pass
    
    @abstractmethod
    def aggregate_metrics(self, worker_outputs: List[Any]) -> Dict[str, float]:
        """Aggregate metrics from multiple worker outputs.
        
        Args:
            worker_outputs: List of outputs from workers
            
        Returns:
            Aggregated metrics dictionary
        """
        pass
