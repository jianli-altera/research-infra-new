"""Output formatting utilities for CLI."""

import json
from typing import List, Dict, Any, Union
from fundamental_ocean.models import (
    BenchmarkExecutionResponse,
    UserExecutionResponse,
    TaskResponse,
    VerificationResultResponse,
    ExecutionAnalysisResponse,
)
from fundamental_ocean.cli.utils.format_utils import (
    _format_table,
    _format_csv,
)


def format_output(data: List[Union[Dict[str, Any], BenchmarkExecutionResponse, UserExecutionResponse, TaskResponse, VerificationResultResponse, ExecutionAnalysisResponse]], output_format: str = "json") -> str:
    """Format query results for CLI output.

    Args:
        data: List of Pydantic models or dictionaries from queries
        output_format: "json", "table", or "csv"

    Returns:
        Formatted string ready for printing
    """
    if not data:
        return "No results found."

    if output_format == "json":
        # Convert Pydantic models to dictionaries for JSON serialization
        if isinstance(data[0], dict):
            # Raw data - already dictionaries
            return json.dumps(data, indent=2, default=str)
        else:
            # Model data - convert to dictionaries
            data_dicts = [item.model_dump() for item in data]
            return json.dumps(data_dicts, indent=2, default=str)
    elif output_format == "csv":
        return _format_csv(data)
    else:  # table
        return _format_table(data)