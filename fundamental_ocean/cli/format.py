"""Output formatting utilities for CLI."""

import json
from typing import List, Dict, Any
from rich.console import Console  # type: ignore
from rich.table import Table  # type: ignore
from rich import box  # type: ignore


def format_output(data: List[Dict[str, Any]], output_format: str = "json") -> str:
    """Format query results for CLI output.

    Args:
        data: List of dictionaries from SDK query
        output_format: "json", "table", or "csv"

    Returns:
        Formatted string ready for printing
    """
    if not data:
        return "No results found."

    if output_format == "json":
        return json.dumps(data, indent=2, default=str)
    elif output_format == "csv":
        return _format_csv(data)
    else:  # table
        return _format_table(data)


def _format_table(data: List[Dict[str, Any]]) -> str:
    """Format as table using Rich."""
    if not data:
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

    # Determine columns based on data type
    all_keys = set(data[0].keys())

    # Priority columns for executions
    if "avg_verification_score" in all_keys:
        columns = [
            "trace_id",
            "task_id",
            "benchmark_run_id",
            "agent_name",
            "avg_verification_score",
        ]
    # For tasks
    elif "user_query" in all_keys:
        columns = ["task_id", "source", "split", "description"]
    # For verifications
    elif "verification_id" in all_keys:
        columns = ["verification_id", "trace_id", "score", "verification_type"]
    # Default: first 5 columns
    else:
        columns = list(all_keys)[:5]

    # Only show columns that exist
    columns = [c for c in columns if c in all_keys]

    # Add columns
    for col in columns:
        if "score" in col:
            table.add_column(col, justify="right", style="green")
        elif col in ["trace_id", "task_id", "benchmark_run_id", "verification_id"]:
            table.add_column(col, style="yellow", overflow="ellipsis")
        else:
            table.add_column(col, overflow="fold")

    # Add rows
    for row_data in data:
        row = []
        for col in columns:
            value = row_data.get(col, "")

            if isinstance(value, (dict, list)):
                # Compact representation for nested data
                if isinstance(value, dict):
                    row.append(f"{{{len(value)} fields}}")
                else:
                    row.append(f"[{len(value)} items]")
            elif value is None:
                row.append("-")
            elif isinstance(value, float) and "score" in col:
                row.append(f"{value:.2f}")
            else:
                row.append(str(value))

        table.add_row(*row)

    # Render to string
    console = Console()
    with console.capture() as capture:
        console.print(table)

    return capture.get().strip()


def _format_csv(data: List[Dict[str, Any]]) -> str:
    """Format as CSV."""
    if not data:
        return ""

    headers = list(data[0].keys())
    lines = [",".join(headers)]

    for row in data:
        csv_row = []
        for header in headers:
            value = row.get(header, "")
            if isinstance(value, (dict, list)):
                csv_row.append(f'"{json.dumps(value, default=str)}"')
            else:
                str_value = str(value) if value is not None else ""
                if '"' in str_value:
                    str_value = str_value.replace('"', '""')
                if "," in str_value or '"' in str_value:
                    csv_row.append(f'"{str_value}"')
                else:
                    csv_row.append(str_value)
        lines.append(",".join(csv_row))

    return "\n".join(lines)
