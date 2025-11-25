"""Project-wide configuration constants.

Centralized configuration for all pipeline components. Import from here instead of
hardcoding values in individual modules.
"""

import os
from pathlib import Path
from typing import Final

from dotenv import load_dotenv

# Load .env file from the data directory
_data_dir = Path(__file__).parent.parent.parent
load_dotenv(_data_dir / ".env")


def get_benchmark_api_key() -> str:
    """Get the benchmark API key from environment variable.

    Returns:
        API key string

    Raises:
        ValueError: If BENCHMARK_API_KEY environment variable is not set
    """
    api_key = os.getenv("BENCHMARK_API_KEY")
    if not api_key:
        raise ValueError(
            "BENCHMARK_API_KEY environment variable is required. "
            "Set it in your .env file or export it in your shell."
        )
    return api_key


# API Configuration
DEFAULT_MAX_CONCURRENT: Final[int] = 20
DEFAULT_TIMEOUT: Final[int] = 300  # seconds

# Benchmark Execution Configuration
TARGET_URL: Final[str] = "https://staging.tryshortcut.ai"
BENCHMARK_API_URL: Final[str] = (
    "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
)
POLL_INTERVAL_SECONDS: Final[int] = 30
USE_LARGE_AGENTS: Final[bool] = True
DEFAULT_MODEL: Final[str] = "claude-sonnet-4-5-20250929"
SPREADSHEETBENCH_AGENT_MODE: Final[str] = "spreadsheetbench-agent"
SIMPLE_ACTION_AGENT_MODE: Final[str] = "simple-action-agent"

# Pipeline Step Prefixes
PREFIX_REFINEMENT: Final[str] = "refinement_"
PREFIX_SCREENING: Final[str] = "screening_"

# Generation/Screening Thresholds
COMPLETION_THRESHOLD: Final[float] = 1.00  # Consider run complete when 100% of tasks finish

# Monitoring and Timeout Configuration
DEFAULT_STALL_TIMEOUT_SECONDS: Final[int] = 240  # 4 minutes with no progress = stall
DEFAULT_WARMUP_SECONDS: Final[int] = 420  # 7 minutes warmup before checking for stalls
SPREADSHEETBENCH_STALL_TIMEOUT: Final[int] = 120  # 2 minutes for SpreadsheetBench

# Repeat Count Defaults (can be overridden per source)
DEFAULT_GENERATION_REPEAT_COUNT: Final[int] = 1
DEFAULT_SCREENING_REPEAT_COUNT: Final[int] = 5
SPREADSHEETBENCH_REPEAT_COUNT: Final[int] = 3

# File Naming Constants
FILE_QUERY: Final[str] = "query.txt"
FILE_INIT: Final[str] = "init.xlsx"
FILE_GOLDEN: Final[str] = "golden.xlsx"
FILE_GOLDEN_DATA_ONLY: Final[str] = "golden_data_only.xlsx"
FILE_GENERATED: Final[str] = "generated.xlsx"
FILE_REFINED: Final[str] = "refined.xlsx"

# File Patterns
PATTERN_INIT: Final[str] = "*init*.xlsx"
PATTERN_AGENT_OUTPUT: Final[str] = "agent_*.xlsx"
