"""
Dagster definitions entry point.

This is the main entry point for Dagster - it defines all assets,
resources, jobs, and schedules for the trace pipeline.

Asset lineage:
    raw_traces
    ├── conversations
    ├── attachments
    │   └── attachment_files
    ├── trace_init_data
    │   └── checkpoints
    └── first_queries
"""

from dagster import Definitions

from .assets import (
    attachment_files,
    attachments,
    checkpoints,
    conversations,
    first_queries,
    raw_traces,
    test_asset,
    trace_init_data,
)
from .jobs import (
    attachments_job,
    checkpoints_job,
    daily_trace_pipeline_job,
    daily_trace_schedule,
    full_trace_pipeline_job,
    weekly_full_pipeline_schedule,
)
from .resources import ModalResource

defs = Definitions(
    assets=[
        # Test asset
        test_asset,
        # Production assets
        raw_traces,
        conversations,
        trace_init_data,
        first_queries,
        attachments,
        attachment_files,
        checkpoints,
    ],
    jobs=[
        daily_trace_pipeline_job,
        full_trace_pipeline_job,
        attachments_job,
        checkpoints_job,
    ],
    schedules=[
        daily_trace_schedule,
        weekly_full_pipeline_schedule,
    ],
    resources={
        "modal": ModalResource(env="longdev"),
    },
)
