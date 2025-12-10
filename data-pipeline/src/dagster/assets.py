"""
Dagster assets for the trace pipeline.

Asset lineage:
    raw_traces
    ├── conversations
    ├── attachments
    │   └── attachment_files
    ├── trace_init_data
    │   └── checkpoints
    └── first_queries
"""

import time

from dagster import (
    AssetExecutionContext,
    DailyPartitionsDefinition,
    RetryPolicy,
    asset,
)

from .resources import ModalResource

# Daily partitions starting from a reasonable date
# Adjust start_date as needed for your data
daily_partitions = DailyPartitionsDefinition(start_date="2024-01-01")

# Test partitions - just a few recent days
test_partitions = DailyPartitionsDefinition(start_date="2025-12-01")


@asset(
    partitions_def=test_partitions,
    group_name="test",
    description="Simple test asset that returns mock data (no Modal calls)",
)
def test_asset(context: AssetExecutionContext) -> dict:
    """
    A simple test asset to verify Dagster is working.
    Does NOT call Modal - just sleeps briefly and returns mock data.
    """
    date = context.partition_key
    context.log.info(f"Running test asset for {date}")

    # Simulate some work
    time.sleep(2)

    context.log.info(f"Test asset completed for {date}")

    return {
        "status": "success",
        "date": date,
        "message": "This is a test - no Modal was called",
    }


# Retry policy for all assets
default_retry_policy = RetryPolicy(max_retries=2, delay=60)


# =============================================================================
# Raw Traces (Root Asset)
# =============================================================================


@asset(
    partitions_def=daily_partitions,
    group_name="traces",
    description="Raw LangSmith traces exported to GCS as Parquet files",
    retry_policy=default_retry_policy,
)
def raw_traces(context: AssetExecutionContext, modal: ModalResource) -> dict:
    """
    Export traces from LangSmith to GCS.

    This is the root asset of the trace pipeline. Exports all traces for the
    partition date to Google Cloud Storage in Parquet format.
    """
    date = context.partition_key
    context.log.info(f"Exporting traces for {date}")

    result = modal.run(
        script="-m src.workers.langsmith_bulk_export",
        date=date,
        timeout=3600,  # 1 hour for large exports
    )

    return result


# =============================================================================
# Level 1: Assets that depend on raw_traces
# =============================================================================


@asset(
    partitions_def=daily_partitions,
    deps=[raw_traces],
    group_name="traces",
    description="Extracted conversations from raw traces",
    retry_policy=default_retry_policy,
)
def conversations(context: AssetExecutionContext, modal: ModalResource) -> dict:
    """
    Extract conversations from raw LangSmith traces.

    Processes the raw traces and extracts structured conversations.
    """
    date = context.partition_key
    context.log.info(f"Extracting conversations for {date}")

    result = modal.run(
        script="-m src.workers.conversation_extraction",
        date=date,
        timeout=1800,  # 30 minutes
    )

    return result


@asset(
    partitions_def=daily_partitions,
    deps=[raw_traces],
    group_name="traces",
    description="Extracted trace initialization metadata",
    retry_policy=default_retry_policy,
)
def trace_init_data(context: AssetExecutionContext, modal: ModalResource) -> dict:
    """
    Extract trace init data from raw traces.

    Extracts initialization metadata from the raw traces.
    """
    date = context.partition_key
    context.log.info(f"Extracting init data for {date}")

    result = modal.run(
        script="-m src.workers.init_file_worker",
        date=date,
        timeout=1800,
    )

    return result


@asset(
    partitions_def=daily_partitions,
    deps=[raw_traces],
    group_name="traces",
    description="First queries extracted from traces",
    retry_policy=default_retry_policy,
)
def first_queries(context: AssetExecutionContext, modal: ModalResource) -> dict:
    """
    Extract first queries from traces.
    """
    date = context.partition_key
    context.log.info(f"Extracting first queries for {date}")

    result = modal.run(
        script="-m src.workers.first_query_worker",
        date=date,
        timeout=1800,
    )

    return result


@asset(
    partitions_def=daily_partitions,
    deps=[raw_traces],
    group_name="attachments",
    description="File attachment references fetched",
    retry_policy=default_retry_policy,
)
def attachments(context: AssetExecutionContext, modal: ModalResource) -> dict:
    """
    Fetch file attachments from traces.
    """
    date = context.partition_key
    context.log.info(f"Fetching attachments for {date}")

    result = modal.run(
        script="-m src.workers.fetch_attachment_worker",
        date=date,
        timeout=1800,
    )

    return result


# =============================================================================
# Level 2: Assets that depend on Level 1 assets
# =============================================================================


@asset(
    partitions_def=daily_partitions,
    deps=[attachments],
    group_name="attachments",
    description="Attachment files downloaded to storage",
    retry_policy=default_retry_policy,
)
def attachment_files(context: AssetExecutionContext, modal: ModalResource) -> dict:
    """
    Download attachment files to storage.

    Depends on: attachments
    """
    date = context.partition_key
    context.log.info(f"Downloading attachments for {date}")

    result = modal.run(
        script="-m src.workers.attachment_downloader",
        date=date,
        timeout=3600,  # 1 hour for large downloads
    )

    return result


@asset(
    partitions_def=daily_partitions,
    deps=[trace_init_data],
    group_name="checkpoints",
    description="Checkpoints downloaded",
    retry_policy=default_retry_policy,
)
def checkpoints(context: AssetExecutionContext, modal: ModalResource) -> dict:
    """
    Download checkpoints from traces.

    Depends on: trace_init_data
    """
    date = context.partition_key
    context.log.info(f"Downloading checkpoints for {date}")

    result = modal.run(
        script="-m src.workers.checkpoint_downloader",
        date=date,
        timeout=3600,
    )

    return result
