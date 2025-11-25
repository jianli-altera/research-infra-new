"""
Core library for LangSmith trace analysis.

This module provides reusable functions for analyzing and working with
LangSmith trace data stored in Parquet format on GCS.
"""

from .analysis import (
    count_unique_traces,
    query_traces,
    get_trace_statistics,
    configure_duckdb_gcs,
)

from .credentials import (
    get_gcs_credentials,
    get_langsmith_credentials,
    get_aws_credentials,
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
]
