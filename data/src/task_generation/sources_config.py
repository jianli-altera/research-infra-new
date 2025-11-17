"""Source configuration mapping for training data generation pipeline.

Each raw data source maps to:
- Preprocessor function
- API tags
- Generation prompts
- Pipeline parameters (repeat counts, thresholds, etc.)
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from data.src.core.config import (
    DEFAULT_MODEL,
    SIMPLE_ACTION_AGENT_MODE,
)
from data.src.preprocessors.acre import preprocess as acre_preprocess
from data.src.preprocessors.big_models import preprocess as big_models_preprocess
from data.src.preprocessors.cpdbox import preprocess as cpdbox_preprocess
from data.src.preprocessors.mentis import preprocess as mentis_preprocess
from data.src.preprocessors.tts_bonus import preprocess as tts_bonus_preprocess
from data.src.preprocessors.tts_drills import preprocess as tts_drills_preprocess
from data.src.preprocessors.tts_tasks import preprocess as tts_tasks_preprocess
from data.src.preprocessors.wsp_accounting import preprocess as wsp_accounting_preprocess
from data.src.task_generation.prompts_generation import (
    ACRE_PROMPT,
    BASE_PROMPT,
    BIG_MODELS_MEDIUM_PROMPT,
    BIG_MODELS_MODULAR_PROMPT,
    CPDBOX_PROMPT,
    MENTIS_PROMPT,
    TTS_DRILLS_PROMPT,
    TTS_TASKS_PROMPT,
    WSP_ACCOUNTING_PROMPT,
)


class SourceName(str, Enum):
    """Available data sources."""

    TTS_DRILLS = "tts_drills"
    TTS_TASKS = "tts_tasks"
    TTS_BONUS = "tts_bonus"
    CPDBOX = "cpdbox"
    WSP_ACCOUNTING = "wsp_accounting"
    ACRE = "acre"
    BIG_MODELS_MODULAR = "big_models_modular"
    BIG_MODELS_MEDIUM = "big_models_medium"
    MENTIS = "mentis"


@dataclass
class SourceConfig:
    """Configuration for a raw data source."""

    # Required fields
    raw_dir: str  # Path to raw source materials
    tag_source: str  # API tag for this source
    preprocessor: Callable  # Preprocessor function with signature: (input_dir, output_dir) -> dict

    # Optional overrides (use defaults if None)
    generation_prompt: str | None = None  # Full generation prompt (defaults to BASE_PROMPT)
    generation_repeat_count: int | None = None
    screening_repeat_count: int | None = None
    model: str | None = None
    agent_mode: str | None = None
    refinement_prompt: str | None = None
    pass_threshold_single_run: float | None = None  # Score threshold for a single run to pass
    pass_threshold_average_run: float | None = None  # Pass rate threshold for task screening


@dataclass
class ResolvedSourceConfig:
    """Source configuration with all defaults resolved (no Optional fields)."""

    raw_dir: str
    tag_source: str
    preprocessor: Callable
    generation_prompt: str
    generation_repeat_count: int
    screening_repeat_count: int
    model: str
    agent_mode: str
    refinement_prompt: str | None  # Can remain optional
    pass_threshold_single_run: float
    pass_threshold_average_run: float


# Default configuration values
DEFAULT_CONFIG = SourceConfig(
    raw_dir="",  # Must be specified per source
    tag_source="",  # Must be specified per source
    preprocessor=lambda x, y: {},  # Must be specified per source
    generation_prompt=BASE_PROMPT,
    generation_repeat_count=20,
    screening_repeat_count=5,
    model=DEFAULT_MODEL,
    agent_mode=SIMPLE_ACTION_AGENT_MODE,
    pass_threshold_single_run=0.8,
    pass_threshold_average_run=0.6,
)


# Source mappings

SOURCE_CONFIGS: dict[SourceName, SourceConfig] = {
    SourceName.TTS_DRILLS: SourceConfig(
        raw_dir="data/sources/tts_drills/",
        tag_source="tts_drills",
        preprocessor=tts_drills_preprocess,
        generation_prompt=TTS_DRILLS_PROMPT,
        generation_repeat_count=25,
        pass_threshold_single_run=0.4,
        pass_threshold_average_run=0.6,
    ),
    SourceName.TTS_TASKS: SourceConfig(
        raw_dir="data/sources/tts_tasks/",
        tag_source="tts_tasks",
        preprocessor=tts_tasks_preprocess,
        generation_prompt=TTS_TASKS_PROMPT,
        generation_repeat_count=25,
        pass_threshold_single_run=0.8,
        pass_threshold_average_run=0.6,
    ),
    SourceName.TTS_BONUS: SourceConfig(
        raw_dir="data/sources/tts_bonus/",
        tag_source="tts_bonus",
        preprocessor=tts_bonus_preprocess,
        generation_prompt=TTS_DRILLS_PROMPT,
        generation_repeat_count=20,
    ),
    SourceName.CPDBOX: SourceConfig(
        raw_dir="data/sources/cpdbox/",
        tag_source="cpdbox",
        preprocessor=cpdbox_preprocess,
        generation_prompt=CPDBOX_PROMPT,
        generation_repeat_count=10,
        pass_threshold_single_run=0.8,
        pass_threshold_average_run=0.6,
    ),
    SourceName.WSP_ACCOUNTING: SourceConfig(
        raw_dir="data/sources/wsp_accounting/",
        tag_source="wsp_accounting",
        preprocessor=wsp_accounting_preprocess,
        generation_prompt=WSP_ACCOUNTING_PROMPT,
        generation_repeat_count=15,
        pass_threshold_single_run=0.7,
        pass_threshold_average_run=0.6,
    ),
    SourceName.ACRE: SourceConfig(
        raw_dir="data/sources/ACRE/",
        tag_source="acre",
        preprocessor=acre_preprocess,
        generation_prompt=ACRE_PROMPT,
        generation_repeat_count=20,
        pass_threshold_single_run=0.8,
        pass_threshold_average_run=0.6,
    ),
    SourceName.BIG_MODELS_MODULAR: SourceConfig(
        raw_dir="data/sources/big_models/",
        tag_source="big_models",
        preprocessor=big_models_preprocess,
        generation_prompt=BIG_MODELS_MODULAR_PROMPT,
        generation_repeat_count=20,
        pass_threshold_single_run=0.8,
        pass_threshold_average_run=0.6,
    ),
    SourceName.BIG_MODELS_MEDIUM: SourceConfig(
        raw_dir="data/sources/big_models/",
        tag_source="big_models_medium",
        preprocessor=big_models_preprocess,
        generation_prompt=BIG_MODELS_MEDIUM_PROMPT,
        generation_repeat_count=5,
        pass_threshold_single_run=0.8,
        pass_threshold_average_run=0.6,
    ),
    SourceName.MENTIS: SourceConfig(
        raw_dir="data/sources/mentis/",
        tag_source="mentis",
        preprocessor=mentis_preprocess,
        generation_prompt=MENTIS_PROMPT,
        generation_repeat_count=20,
        pass_threshold_single_run=0.8,
        pass_threshold_average_run=0.6,
    ),
}


# Helper functions


def get_source_config(source_name: SourceName) -> ResolvedSourceConfig:
    """Get config for a source, with defaults applied.

    Args:
        source_name: Name of the source (SourceName enum)

    Returns:
        ResolvedSourceConfig with all defaults applied (no None values except refinement_prompt)
    """
    config = SOURCE_CONFIGS[source_name]

    # Apply defaults for None values
    # Type assertions are safe because DEFAULT_CONFIG has all non-None values for these fields
    generation_prompt = config.generation_prompt or DEFAULT_CONFIG.generation_prompt
    assert generation_prompt is not None
    generation_repeat_count = (
        config.generation_repeat_count or DEFAULT_CONFIG.generation_repeat_count
    )
    assert generation_repeat_count is not None
    screening_repeat_count = config.screening_repeat_count or DEFAULT_CONFIG.screening_repeat_count
    assert screening_repeat_count is not None
    model = config.model or DEFAULT_CONFIG.model
    assert model is not None
    agent_mode = config.agent_mode or DEFAULT_CONFIG.agent_mode
    assert agent_mode is not None
    pass_threshold_single_run = (
        config.pass_threshold_single_run or DEFAULT_CONFIG.pass_threshold_single_run
    )
    assert pass_threshold_single_run is not None
    pass_threshold_average_run = (
        config.pass_threshold_average_run or DEFAULT_CONFIG.pass_threshold_average_run
    )
    assert pass_threshold_average_run is not None

    return ResolvedSourceConfig(
        raw_dir=config.raw_dir,
        tag_source=config.tag_source,
        preprocessor=config.preprocessor,
        generation_prompt=generation_prompt,
        generation_repeat_count=generation_repeat_count,
        screening_repeat_count=screening_repeat_count,
        model=model,
        agent_mode=agent_mode,
        refinement_prompt=config.refinement_prompt,
        pass_threshold_single_run=pass_threshold_single_run,
        pass_threshold_average_run=pass_threshold_average_run,
    )
