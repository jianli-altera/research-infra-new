"""
Filter condition parser for SQL queries.
"""

from typing import Tuple, List


class FilterParser:
    """Helper class for parsing filter conditions."""

    AGGREGATE_FUNCTIONS = ["AVG(", "COUNT(", "SUM(", "MIN(", "MAX("]
    AGGREGATE_ALIASES = [
        "avg_verification_score",
        "verification_count",
        "min_verification_score",
        "max_verification_score",
    ]

    # Mapping of aliases to their SQL aggregate functions
    ALIAS_MAPPINGS = {
        "avg_verification_score": "AVG(vr.score)",
        "verification_count": "COUNT(vr.verification_id)",
        "min_verification_score": "MIN(vr.score)",
        "max_verification_score": "MAX(vr.score)",
    }

    @staticmethod
    def parse_filter_condition(condition: str) -> Tuple[str, str]:
        """
        Parse a filter condition and determine if it should go in WHERE or HAVING clause.

        Args:
            condition: Filter condition string

        Returns:
            Tuple of (where_clause, having_clause)
        """
        if not condition:
            return "", ""

        # Replace aliases with their actual aggregate functions for HAVING clause
        having_condition = condition
        for alias, replacement in FilterParser.ALIAS_MAPPINGS.items():
            if alias in condition:
                having_condition = having_condition.replace(alias, replacement)

        # Check if condition contains aggregate functions or aliases
        has_aggregates = any(
            agg in condition for agg in FilterParser.AGGREGATE_FUNCTIONS
        ) or any(alias in condition for alias in FilterParser.AGGREGATE_ALIASES)

        if has_aggregates:
            return "", having_condition
        else:
            return condition, ""

    @staticmethod
    def validate_condition(condition: str) -> Tuple[bool, str]:
        """
        Validate a filter condition for basic SQL injection protection.

        Args:
            condition: Filter condition to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        if not condition:
            return True, ""

        # Basic validation - check for dangerous SQL keywords
        dangerous_keywords = [
            "DROP",
            "DELETE",
            "INSERT",
            "UPDATE",
            "ALTER",
            "CREATE",
            "TRUNCATE",
            "EXEC",
            "EXECUTE",
            "--",
            "/*",
            "*/",
        ]

        condition_upper = condition.upper()
        for keyword in dangerous_keywords:
            if keyword in condition_upper:
                return False, f"Dangerous SQL keyword detected: {keyword}"

        # Check for balanced parentheses
        if condition.count("(") != condition.count(")"):
            return False, "Unbalanced parentheses in condition"

        return True, ""

    @staticmethod
    def get_available_fields() -> dict:
        """
        Get available fields for filtering.

        Returns:
            Dictionary of field categories and their available fields
        """
        return {
            "trace_fields": [
                "t.task_id",
                "t.benchmark_run_id",
                "t.duration_ms",
                "t.code_execution_environment",
                "t.source",
                "t.trace_type",
            ],
            "agent_fields": ["at.agent_name", "at.model"],
            "verification_fields": ["vr.score", "vr.type", "vr.verification_id"],
            "aggregate_fields": [
                "avg_verification_score",
                "verification_count",
                "min_verification_score",
                "max_verification_score",
            ],
            "aggregate_functions": [
                "AVG(vr.score)",
                "COUNT(vr.verification_id)",
                "MIN(vr.score)",
                "MAX(vr.score)",
            ],
        }

    @staticmethod
    def suggest_corrections(condition: str) -> List[str]:
        """
        Suggest corrections for common filter condition mistakes.

        Args:
            condition: Filter condition that may have errors

        Returns:
            List of suggested corrections
        """
        suggestions = []

        # Common typos and corrections
        common_corrections = {
            "verification_score": "avg_verification_score",
            "score": "vr.score or avg_verification_score",
            "agent": "at.agent_name",
            "model": "at.model",
            "task": "t.task_id",
            "environment": "t.code_execution_environment",
        }

        for typo, correction in common_corrections.items():
            if typo in condition.lower() and correction.split()[0] not in condition:
                suggestions.append(f"Did you mean '{correction}' instead of '{typo}'?")

        # Check for missing table prefixes
        if (
            "score" in condition
            and "vr.score" not in condition
            and "avg_verification_score" not in condition
        ):
            suggestions.append(
                "Consider using 'vr.score' for individual scores or 'avg_verification_score' for aggregated scores"
            )

        return suggestions
