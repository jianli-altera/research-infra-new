from typing import Any, Dict, List, Tuple, Union

from rich import box  # type: ignore
from rich.console import Console  # type: ignore
from rich.table import Table  # type: ignore

from fundamental_ocean.models import (
    BenchmarkExecutionResponse,
    ExecutionAnalysisResponse,
    TaskResponse,
    UserExecutionResponse,
    VerificationResultResponse,
)

# Column configuration for each model type
MODEL_COLUMNS = {
    BenchmarkExecutionResponse: [
        "benchmark_run_id",
        "task_id",
        "source",
        "avg_verification_score",
    ],
    UserExecutionResponse: [
        "source",
        "code_execution_environment",
        "started_at",
        "duration_ms",
    ],
    TaskResponse: ["task_id", "source", "split", "description"],
    VerificationResultResponse: ["verification_id", "trace_id", "score", "type"],
    ExecutionAnalysisResponse: [
        "benchmark_run_id",
        "task_id",
        "trace_ids",
        "analysis",
    ],
}


# ============================================================================
# Formatting Functions
# ============================================================================


def _format_table(
    data: List[
        Union[
            Dict[str, Any],
            BenchmarkExecutionResponse,
            UserExecutionResponse,
            TaskResponse,
            VerificationResultResponse,
            ExecutionAnalysisResponse,
        ]
    ],
) -> str:
    """Format as table using Rich."""
    if not data:
        return "No results found."

    headers, processed_rows = _extract_data(data)
    return _create_rich_table(headers, processed_rows)


def _format_csv(
    data: List[
        Union[
            Dict[str, Any],
            BenchmarkExecutionResponse,
            UserExecutionResponse,
            TaskResponse,
            VerificationResultResponse,
            ExecutionAnalysisResponse,
        ]
    ],
) -> str:
    """Format as CSV by extracting data from table object."""
    if not data:
        return ""

    headers, processed_rows = _extract_data(data)
    if not headers:
        return ""

    lines = [",".join(headers)]

    # Use the processed rows from the table
    for row in processed_rows:
        csv_row = []
        for value in row:
            # Handle CSV escaping
            if '"' in value:
                value = value.replace('"', '""')
            if "," in value or '"' in value:
                csv_row.append(f'"{value}"')
            else:
                csv_row.append(value)
        lines.append(",".join(csv_row))

    return "\n".join(lines)


# ============================================================================
# Core Utility Functions
# ============================================================================


def _format_value(value: Any, column_name: str) -> str:
    """Format a value for display in tables/CSV.

    Args:
        value: The value to format
        column_name: Name of the column (used for special formatting rules)

    Returns:
        Formatted string value
    """
    if isinstance(value, dict):
        return f"{{{len(value)} fields}}"
    elif isinstance(value, list):
        return f"[{len(value)} items]"
    elif value is None:
        return "-"
    elif isinstance(value, float) and "score" in column_name:
        return f"{value:.2f}"
    elif isinstance(value, str):
        return value[:50] + "..." if len(value) > 50 else value
    else:
        return str(value)


def _get_columns_for_model(
    model_instance: Union[
        BenchmarkExecutionResponse,
        UserExecutionResponse,
        TaskResponse,
        VerificationResultResponse,
        ExecutionAnalysisResponse,
    ],
) -> List[str]:
    """Get appropriate columns for a Pydantic model type.

    Args:
        model_instance: Instance of a Pydantic model

    Returns:
        List of column names to display for this model type
    """
    model_type = type(model_instance)
    if model_type not in MODEL_COLUMNS:
        raise ValueError(f"Unsupported model type: {model_type}")

    columns = MODEL_COLUMNS[model_type]
    available_fields = model_instance.model_fields.keys()
    return [col for col in columns if col in available_fields]


# ============================================================================
# Data Processing Functions
# ============================================================================


def _extract_data(
    data: List[
        Union[
            Dict[str, Any],
            BenchmarkExecutionResponse,
            UserExecutionResponse,
            TaskResponse,
            VerificationResultResponse,
            ExecutionAnalysisResponse,
        ]
    ],
) -> Tuple[List[str], List[List[str]]]:
    """Extract headers and processed rows from data.

    Returns:
        Tuple of (headers, processed_rows)
    """
    if not data:
        return [], []

    # Determine columns and data access method
    first_item = data[0]
    if isinstance(first_item, dict):
        # Raw data - use all keys as columns
        columns = list(first_item.keys())
        get_value = lambda row, col: row.get(col, "")
    else:
        # Model data - use configured columns
        columns = _get_columns_for_model(first_item)
        get_value = lambda row, col: getattr(row, col, "")
        
    # Process rows
    processed_rows = []
    for row_data in data:
        row = []
        for col in columns:
            value = get_value(row_data, col)
            formatted_value = _format_value(value, col)
            row.append(formatted_value)
        processed_rows.append(row)
        
    return columns, processed_rows


# ============================================================================
# Table Creation Functions
# ============================================================================


def _create_rich_table(headers: List[str], processed_rows: List[List[str]]) -> str:
    """Create and render a Rich table from headers and processed rows.

    Args:
        headers: List of column headers
        processed_rows: List of processed row data

    Returns:
        Rendered table as string
    """
    if not headers:
        return "No results found."

    # Create table
    table = Table(
        show_header=True,
        header_style="bold cyan",
        box=box.SIMPLE,
        padding=(0, 1),
        collapse_padding=True,
        expand=True,
        show_lines=False,
    )

    # Add columns with styling
    for col in headers:
        if "score" in col:
            table.add_column(col, justify="right", style="green")
        elif col in ["task_id", "benchmark_run_id", "verification_id", "trace_id"]:
            table.add_column(col, style="yellow", overflow="ellipsis")
        else:
            table.add_column(col, overflow="fold")

    # Add rows
    for row in processed_rows:
        table.add_row(*row)

    # Render to string
    console = Console()
    with console.capture() as capture:
        console.print(table)

    return capture.get().strip()
