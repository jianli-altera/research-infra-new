"""
Dagster jobs and schedules for the trace pipeline.

Asset lineage:
    raw_traces
    ├── conversations
    ├── attachments
    │   └── attachment_files
    ├── trace_init_data
    │   └── checkpoints
    └── first_queries
"""

from dagster import (
    AssetSelection,
    ScheduleDefinition,
    define_asset_job,
)

# Job that materializes the core daily pipeline assets
# raw_traces -> (conversations, trace_init_data, first_queries)
daily_trace_pipeline_job = define_asset_job(
    name="daily_trace_pipeline",
    selection=AssetSelection.assets(
        "raw_traces",
        "conversations",
        "trace_init_data",
        "first_queries",
    ),
    description="Daily pipeline: export traces, extract conversations, init data, and first queries",
)

# Job that materializes all trace-related assets (traces group)
full_trace_pipeline_job = define_asset_job(
    name="full_trace_pipeline",
    selection=AssetSelection.groups("traces"),
    description="Full trace pipeline including all extractions",
)

# Job for attachments (attachments -> attachment_files)
attachments_job = define_asset_job(
    name="attachments_pipeline",
    selection=AssetSelection.groups("attachments"),
    description="Fetch and download attachments",
)

# Job for checkpoints (depends on trace_init_data)
checkpoints_job = define_asset_job(
    name="checkpoints_pipeline",
    selection=AssetSelection.assets("trace_init_data", "checkpoints"),
    description="Extract init data and download checkpoints",
)

# Schedule: Run daily at 2 AM UTC
daily_trace_schedule = ScheduleDefinition(
    job=daily_trace_pipeline_job,
    cron_schedule="0 2 * * *",  # 2 AM UTC daily
    execution_timezone="UTC",
    description="Run the daily trace pipeline at 2 AM UTC",
)

# Schedule: Run full pipeline weekly on Sunday at 3 AM UTC
weekly_full_pipeline_schedule = ScheduleDefinition(
    job=full_trace_pipeline_job,
    cron_schedule="0 3 * * 0",  # Sunday 3 AM UTC
    execution_timezone="UTC",
    description="Run the full trace pipeline weekly on Sunday",
)
