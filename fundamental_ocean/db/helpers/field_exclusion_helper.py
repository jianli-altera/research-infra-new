"""
Field exclusion helper for JSON output filtering.
"""

from typing import List, Dict, Any


class FieldExclusionHelper:
    """Helper class for handling field exclusions."""

    @staticmethod
    def apply_field_exclusions(data: Dict[str, Any], exclude_fields: List[str]):
        """
        Apply field exclusions to a data dictionary, supporting nested fields with dot notation.

        Args:
            data: Dictionary to modify
            exclude_fields: List of field paths to exclude (e.g., ['agent_trace', 'verifications.verifier_agent_trace'])
        """
        for field_path in exclude_fields:
            if "." in field_path:
                parts = field_path.split(".")
                FieldExclusionHelper._exclude_nested_field(data, parts)
            else:
                if field_path in data:
                    del data[field_path]

    @staticmethod
    def _exclude_nested_field(data: Dict[str, Any], field_parts: List[str]):
        """
        Recursively exclude a nested field from data structure.

        Args:
            data: Dictionary to modify
            field_parts: List of field path components (e.g., ['verifications', 'verifier_agent_trace'])
        """
        if len(field_parts) == 1:
            # Base case: remove the field
            field_name = field_parts[0]
            if isinstance(data, dict) and field_name in data:
                del data[field_name]
            elif isinstance(data, list):
                # If data is a list, apply to all items
                for item in data:
                    if isinstance(item, dict) and field_name in item:
                        del item[field_name]
        else:
            # Recursive case: go deeper
            current_field = field_parts[0]
            remaining_parts = field_parts[1:]

            if isinstance(data, dict) and current_field in data:
                if isinstance(data[current_field], list):
                    # Apply to all items in the list
                    for item in data[current_field]:
                        if isinstance(item, dict):
                            FieldExclusionHelper._exclude_nested_field(
                                item, remaining_parts
                            )
                elif isinstance(data[current_field], dict):
                    # Apply to the nested dictionary
                    FieldExclusionHelper._exclude_nested_field(
                        data[current_field], remaining_parts
                    )

    @staticmethod
    def validate_exclusion_fields(exclude_fields: List[str]) -> List[str]:
        """
        Validate and normalize field exclusion paths.

        Args:
            exclude_fields: List of field paths to validate

        Returns:
            List of validated field paths
        """
        if not exclude_fields:
            return []

        valid_fields = []
        for field in exclude_fields:
            # Remove empty strings and whitespace
            field = field.strip()
            if field:
                valid_fields.append(field)

        return valid_fields

    @staticmethod
    def get_excluded_field_summary(exclude_fields: List[str]) -> str:
        """
        Get a human-readable summary of excluded fields.

        Args:
            exclude_fields: List of field paths

        Returns:
            Formatted string describing excluded fields
        """
        if not exclude_fields:
            return "None"

        top_level = []
        nested = []

        for field in exclude_fields:
            if "." in field:
                nested.append(field)
            else:
                top_level.append(field)

        summary_parts = []
        if top_level:
            summary_parts.append(f"Top-level: {', '.join(top_level)}")
        if nested:
            summary_parts.append(f"Nested: {', '.join(nested)}")

        return "; ".join(summary_parts)
