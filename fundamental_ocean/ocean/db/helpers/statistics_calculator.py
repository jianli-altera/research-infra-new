"""
Statistics calculator for query results.
"""

from typing import List, Dict, Any


class StatisticsCalculator:
    """Helper class for calculating query statistics."""

    @staticmethod
    def calculate_execution_stats(results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculate statistics for execution results."""
        if not results:
            return {}

        scores = [
            r.get("avg_verification_score", 0)
            for r in results
            if r.get("avg_verification_score") is not None
        ]
        durations = [
            r.get("duration_ms", 0) for r in results if r.get("duration_ms") is not None
        ]
        agents = [r.get("agent_name", "") for r in results if r.get("agent_name")]
        environments = [
            r.get("code_execution_environment", "")
            for r in results
            if r.get("code_execution_environment")
        ]

        stats = {}

        if scores:
            stats["avg_score"] = sum(scores) / len(scores)
            stats["min_score"] = min(scores)
            stats["max_score"] = max(scores)

        if durations:
            stats["avg_duration"] = sum(durations) / len(durations)
            stats["min_duration"] = min(durations)
            stats["max_duration"] = max(durations)

        if agents:
            stats["unique_agents"] = len(set(agents))

        if environments:
            stats["unique_environments"] = len(set(environments))

        return stats

    @staticmethod
    def calculate_verification_stats(results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculate statistics for verification results."""
        if not results:
            return {}

        scores = [r.get("score", 0) for r in results if r.get("score") is not None]
        types = [r.get("type", "") for r in results if r.get("type")]

        stats = {}

        if scores:
            stats["avg_score"] = sum(scores) / len(scores)
            stats["min_score"] = min(scores)
            stats["max_score"] = max(scores)

        if types:
            stats["unique_types"] = len(set(types))

        return stats

    @staticmethod
    def calculate_task_stats(results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculate statistics for task results."""
        if not results:
            return {}

        execution_counts = [
            r.get("execution_count", 0)
            for r in results
            if r.get("execution_count") is not None
        ]
        avg_scores = [
            r.get("avg_score", 0) for r in results if r.get("avg_score") is not None
        ]

        stats = {}

        if execution_counts:
            stats["total_executions"] = sum(execution_counts)
            stats["avg_executions_per_task"] = sum(execution_counts) / len(
                execution_counts
            )

        if avg_scores:
            stats["overall_avg_score"] = sum(avg_scores) / len(avg_scores)
            stats["min_task_score"] = min(avg_scores)
            stats["max_task_score"] = max(avg_scores)

        return stats

    @staticmethod
    def calculate_raw_query_stats(results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculate statistics for raw query results."""
        if not results:
            return {}

        stats = {}

        # Get column count from first result
        if results:
            stats["columns_count"] = len(results[0].keys())

        # Detect and calculate stats for common columns
        detected_stats = {}

        # Check for common numeric columns and calculate stats
        numeric_columns = [
            ("score", "Score"),
            ("avg_verification_score", "Avg verification score"),
            ("duration_ms", "Duration"),
            ("verification_count", "Verification count"),
        ]

        for col_name, display_name in numeric_columns:
            values = []
            for r in results:
                if col_name in r and r[col_name] is not None:
                    try:
                        values.append(float(r[col_name]))
                    except (ValueError, TypeError):
                        continue

            if values:
                if col_name == "duration_ms":
                    # Convert duration to seconds for display
                    avg_val = sum(values) / len(values) / 1000
                    min_val = min(values) / 1000
                    max_val = max(values) / 1000
                    detected_stats[display_name] = (
                        f"avg {avg_val:.1f}s (range: {min_val:.1f}s-{max_val:.1f}s)"
                    )
                else:
                    avg_val = sum(values) / len(values)
                    min_val = min(values)
                    max_val = max(values)
                    detected_stats[display_name] = (
                        f"avg {avg_val:.2f} (range: {min_val:.2f}-{max_val:.2f})"
                    )

        # Check for categorical columns
        categorical_columns = [
            ("agent_name", "Unique agents"),
            ("code_execution_environment", "Unique environments"),
            ("task_id", "Unique tasks"),
            ("type", "Unique types"),
            ("source", "Unique sources"),
        ]

        for col_name, display_name in categorical_columns:
            values = []
            for r in results:
                if col_name in r and r[col_name]:
                    values.append(r[col_name])

            if values:
                detected_stats[display_name] = len(set(values))

        if detected_stats:
            stats["detected_stats"] = detected_stats

        return stats
