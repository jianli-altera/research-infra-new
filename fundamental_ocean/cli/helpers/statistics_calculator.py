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
            r.get("duration_ms", 0)
            for r in results
            if r.get("duration_ms") is not None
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
            r.get("avg_score", 0) 
            for r in results 
            if r.get("avg_score") is not None
        ]
        
        stats = {}
        
        if execution_counts:
            stats["total_executions"] = sum(execution_counts)
            stats["avg_executions_per_task"] = sum(execution_counts) / len(execution_counts)
        
        if avg_scores:
            stats["overall_avg_score"] = sum(avg_scores) / len(avg_scores)
            stats["min_task_score"] = min(avg_scores)
            stats["max_task_score"] = max(avg_scores)
        
        return stats
