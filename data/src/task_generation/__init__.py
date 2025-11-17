"""Task generation pipeline module.

Multi-step workflow for generating training data:
1. Preprocessing: Convert raw sources to standardized format
2. Generation: Generate initial tasks from materials
3. Refinement: Refine for verifiability
4. Split: Create init/golden pairs
5. Screening: Multi-run verification
6. Filtering: Filter by pass rate threshold
"""

from data.src.task_generation.pipeline import PipelineConfig, run_pipeline
from data.src.task_generation.sources_config import SourceName, get_source_config

__all__ = [
    "PipelineConfig",
    "run_pipeline",
    "SourceName",
    "get_source_config",
]
