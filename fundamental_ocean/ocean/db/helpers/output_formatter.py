"""
Output formatter using Rich library for better table formatting.
"""

import json
from typing import List, Dict, Any
from rich.console import Console
from rich.table import Table
from rich.text import Text
from rich import box


class OutputFormatter:
    """Output formatter using Rich for beautiful, responsive tables."""

    @staticmethod
    def format_output(data: List[Dict[str, Any]], output_format: str = "table") -> str:
        """
        Format query results for output.

        Args:
            data: List of dictionaries containing query results
            output_format: Output format ('table', 'json', 'csv')

        Returns:
            Formatted string ready for output
        """
        if not data:
            return "No results found."

        if output_format == "json":
            return json.dumps(data, indent=2, default=str)
        elif output_format == "csv":
            return OutputFormatter._format_csv(data)
        else:  # table format
            return OutputFormatter._format_table(data)

    @staticmethod
    def _format_table(data: List[Dict[str, Any]]) -> str:
        """Format data as a table using Rich - much simpler!"""
        if not data:
            return "No results found."

        # Create a Rich table with nice styling
        table = Table(
            show_header=True,
            header_style="bold cyan",
            box=box.SIMPLE,  # Clean, minimal borders
            padding=(0, 1),  # Compact padding
            collapse_padding=True,
            expand=True,  # Expand to use available terminal width
            show_lines=False,
            pad_edge=False,
            min_width=None,
        )

        # Get all unique keys from the data
        all_keys = set()
        for row in data:
            all_keys.update(row.keys())

        # Priority columns to show by default (only these will be displayed)
        priority_columns = [
            "task_id",
            "benchmark_run_id",
            "agent_name",
            "avg_verification_score",
        ]

        # Only show priority columns that exist in the data
        headers = []
        for col in priority_columns:
            if col in all_keys:
                headers.append(col)

        # If no priority columns exist, show first 5 columns
        if not headers and all_keys:
            headers = sorted(list(all_keys))[:5]

        # Add columns to the table with appropriate styling
        for header in headers:
            # Configure column based on content type
            if "score" in header.lower():
                table.add_column(header, justify="right", style="green", no_wrap=False)
            elif header in ["trace_id", "task_id", "benchmark_run_id"]:
                table.add_column(
                    header, style="yellow", overflow="ellipsis", no_wrap=True
                )
            elif header == "agent_name":
                table.add_column(header, style="magenta", no_wrap=True)
            elif "duration" in header:
                table.add_column(header, justify="right", style="blue")
            elif header in ["started_at", "ended_at"]:
                table.add_column(header, style="dim")
            else:
                table.add_column(header, overflow="fold")

        # Add rows to the table
        for row_data in data:
            row_values = []
            for header in headers:
                value = row_data.get(header, "")

                if isinstance(value, (dict, list)):
                    # For complex objects, show a preview
                    if isinstance(value, dict):
                        preview = f"{{{len(value)} fields}}"
                    else:
                        preview = f"[{len(value)} items]"
                    row_values.append(Text(preview, style="dim italic"))
                elif value is None or value == "":
                    row_values.append(Text("-", style="dim"))
                elif isinstance(value, (int, float)) and "score" in header:
                    # Format scores nicely
                    row_values.append(Text(f"{value:.2f}", style="bold green"))
                elif isinstance(value, float):
                    row_values.append(f"{value:.2f}")
                else:
                    row_values.append(str(value))

            table.add_row(*row_values)

        # Create a console and render the table
        console = Console()

        # Rich automatically handles terminal width and wrapping!
        with console.capture() as capture:
            console.print(table)

        return capture.get().strip()

    @staticmethod
    def _format_csv(data: List[Dict[str, Any]]) -> str:
        """Format data as CSV."""
        if not data:
            return ""

        headers = list(data[0].keys())
        csv_lines = [",".join(headers)]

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
                    csv_row.append(
                        f'"{str_value}"'
                        if "," in str_value or '"' in str_value
                        else str_value
                    )
            csv_lines.append(",".join(csv_row))

        return "\n".join(csv_lines)

    @staticmethod
    def get_supported_formats() -> List[str]:
        """Get list of supported output formats."""
        return ["table", "json", "csv"]

    @staticmethod
    def validate_format(output_format: str) -> bool:
        """Validate if the output format is supported."""
        return output_format in OutputFormatter.get_supported_formats()
