"""
Core library for LangSmith trace analysis.

This module provides reusable functions for analyzing and working with
LangSmith trace data stored in Parquet format on GCS.
"""

from .analysis import (
    configure_duckdb_gcs,
    count_unique_traces,
    get_trace_statistics,
    query_traces,
)
from .conversation_extraction import (
    calculate_statistics,
    conversations_to_parquet_rows,
    extract_conversations_for_trace,
    extract_conversations_from_dataframe,
    find_maximal_sequences,
    get_messages_from_llm_run,
    is_prefix_of,
)
from .credentials import (
    get_aws_credentials,
    get_gcs_credentials,
    get_langsmith_credentials,
    validate_credentials,
)

__all__ = [
    # Analysis functions
    "count_unique_traces",
    "query_traces",
    "get_trace_statistics",
    "configure_duckdb_gcs",
    # Credential functions
    "get_gcs_credentials",
    "get_langsmith_credentials",
    "get_aws_credentials",
    "validate_credentials",
    # Extraction functions
    "get_messages_from_llm_run",
    "is_prefix_of",
    "find_maximal_sequences",
    "extract_conversations_for_trace",
    "extract_conversations_from_dataframe",
    "calculate_statistics",
    "conversations_to_parquet_rows",
]
