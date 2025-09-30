"""
Output formatter for different data formats.
"""

import json
from typing import List, Dict, Any
from tabulate import tabulate


class OutputFormatter:
    """Helper class for formatting output."""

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
            return OutputFormatter._format_json(data)
        elif output_format == "csv":
            return OutputFormatter._format_csv(data)
        else:  # table format
            return OutputFormatter._format_table(data)

    @staticmethod
    def _format_json(data: List[Dict[str, Any]]) -> str:
        """Format data as JSON."""
        return json.dumps(data, indent=2, default=str)

    @staticmethod
    def _format_csv(data: List[Dict[str, Any]]) -> str:
        """Format data as CSV."""
        if not data:
            return ""

        headers = list(data[0].keys())
        csv_lines = [",".join(headers)]

        for row in data:
            # Handle nested objects by converting to string
            csv_row = []
            for header in headers:
                value = row.get(header, "")
                if isinstance(value, (dict, list)):
                    # Convert complex objects to JSON string for CSV
                    csv_row.append(f'"{json.dumps(value, default=str)}"')
                else:
                    # Escape quotes and handle None values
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
    def _format_table(data: List[Dict[str, Any]]) -> str:
        """Format data as a table."""
        # For table format, we need to handle nested objects
        simplified_data = []
        for row in data:
            simplified_row = {}
            for key, value in row.items():
                if isinstance(value, (dict, list)):
                    # Truncate complex objects for table display
                    simplified_row[key] = OutputFormatter._truncate_complex_value(value)
                else:
                    simplified_row[key] = value
            simplified_data.append(simplified_row)

        return tabulate(simplified_data, headers="keys", tablefmt="grid")

    @staticmethod
    def _truncate_complex_value(value: Any, max_length: int = 50) -> str:
        """
        Truncate complex values for table display.

        Args:
            value: The value to truncate
            max_length: Maximum length of the truncated string

        Returns:
            Truncated string representation
        """
        if isinstance(value, dict):
            if not value:
                return "{}"
            # Show first few keys
            keys = list(value.keys())[:2]
            preview = {k: value[k] for k in keys}
            str_repr = json.dumps(preview, default=str)
            if len(keys) < len(value):
                str_repr = str_repr[:-1] + ", ...}"
        elif isinstance(value, list):
            if not value:
                return "[]"
            # Show first few items
            preview = value[:2]
            str_repr = json.dumps(preview, default=str)
            if len(preview) < len(value):
                str_repr = str_repr[:-1] + ", ...]"
        else:
            str_repr = str(value)

        if len(str_repr) > max_length:
            return str_repr[: max_length - 3] + "..."
        return str_repr

    @staticmethod
    def get_supported_formats() -> List[str]:
        """Get list of supported output formats."""
        return ["table", "json", "csv"]

    @staticmethod
    def validate_format(output_format: str) -> bool:
        """Validate if the output format is supported."""
        return output_format in OutputFormatter.get_supported_formats()
