"""Configuration management for longcut benchmarks."""

import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class LongcutConfig:
    """Configuration for longcut benchmark execution.

    This centralizes all AWS and execution parameters that were previously
    hardcoded in run_longcut_impl. Values can be overridden via environment
    variables for different deployment environments.
    """

    # AWS Resources
    region: str = field(
        default_factory=lambda: os.getenv("LONGCUT_AWS_REGION", "us-west-1")
    )
    sqs_queue_url: str = field(
        default_factory=lambda: os.getenv(
            "LONGCUT_SQS_QUEUE_URL",
            "https://sqs.us-west-1.amazonaws.com/411731113094/longcut-zweihander-sqs.fifo",
        )
    )
    dynamodb_table: str = field(
        default_factory=lambda: os.getenv(
            "LONGCUT_DYNAMODB_TABLE", "longcut-zweihander-ddb"
        )
    )
    iam_role_arn: str = field(
        default_factory=lambda: os.getenv(
            "LONGCUT_IAM_ROLE_ARN",
            "arn:aws:iam::411731113094:role/longcut-zweihander-modal-runner",
        )
    )

    # Polling behavior
    poll_interval_seconds: int = field(
        default_factory=lambda: int(os.getenv("LONGCUT_POLL_INTERVAL", "10"))
    )
    max_poll_timeout_seconds: int = field(
        default_factory=lambda: int(os.getenv("LONGCUT_MAX_TIMEOUT", "6000"))
    )

    # Output paths
    base_output_dir: str = field(
        default_factory=lambda: os.getenv("LONGCUT_OUTPUT_DIR", "/data/benchmark_runs")
    )

    def __post_init__(self):
        """Validate required configuration."""
        if not self.sqs_queue_url:
            raise ValueError("LONGCUT_SQS_QUEUE_URL must be set")
        if not self.dynamodb_table:
            raise ValueError("LONGCUT_DYNAMODB_TABLE must be set")
        if not self.iam_role_arn:
            raise ValueError("LONGCUT_IAM_ROLE_ARN must be set")

    def get_output_dir(self, benchmark_id: str, task_id: str, run_id: str) -> str:
        """Get output directory path for a specific run."""
        return f"{self.base_output_dir}/{benchmark_id}/{task_id}/{run_id}"


# Global config instance
_config: Optional[LongcutConfig] = None


def get_config() -> LongcutConfig:
    """Get or create the global longcut configuration."""
    global _config
    if _config is None:
        _config = LongcutConfig()
    return _config


def reset_config():
    """Reset configuration (useful for testing)."""
    global _config
    _config = None
