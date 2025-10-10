"""Task queries (Layer 2) - Domain-specific query interface."""

from typing import List, Optional

from fundamental_ocean.db.database import Database
from fundamental_ocean.models import TaskResponse
from fundamental_ocean.db.analyses import ExecutionAnalysisQueries


class TaskQueries:
    """Query interface for benchmark tasks.

    This is Layer 2 of the Ocean SDK - provides domain-specific queries
    with common filters as parameters.
    """

    def __init__(self, db: Database):
        """Initialize with database connection.

        Args:
            db: Database instance
        """
        self.db = db

    def query(
        self,
        *,
        task_id: Optional[str] = None,
        source: Optional[str] = None,
        split: Optional[str] = None,
        filter: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[TaskResponse]:
        """Query benchmark tasks.

        Args:
            task_id: Filter by specific task ID
            source: Filter by source (e.g., "longcut", "shortcut")
            split: Filter by data split ("train", "test", "val")
            filter: Raw SQL WHERE clause (escape hatch)
            limit: Maximum number of results

        Returns:
            List of TaskResponse models

        Example:
            tasks = ocean.tasks.query(
                split="train",
                limit=100
            )

            # Search by content using filter
            tasks = ocean.tasks.query(
                filter="user_query ILIKE '%spreadsheet%'"
            )
        """
        where_clauses = []

        if task_id:
            where_clauses.append(f"task_id = '{task_id}'")
        if source:
            where_clauses.append(f"source = '{source}'")
        # Note: split column may not exist in all deployments
        # Only add if explicitly filtering by it
        if split and split != "train":  # Don't filter if using default
            where_clauses.append(f"split = '{split}'")
        if filter:
            where_clauses.append(filter)

        # Build query
        query = """
        SELECT *
        FROM benchmark_test_cases
        """

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        query += " ORDER BY created_at DESC"

        if limit:
            query += f" LIMIT {limit}"

        results = self.db.execute(query)

        # Convert datetime objects to strings for Pydantic validation
        processed_results = []
        for result in results:
            processed_result = dict(result)
            # Convert datetime fields to ISO format strings
            if processed_result.get('created_at') and hasattr(processed_result['created_at'], 'isoformat'):
                processed_result['created_at'] = processed_result['created_at'].isoformat()
            if processed_result.get('updated_at') and hasattr(processed_result['updated_at'], 'isoformat'):
                processed_result['updated_at'] = processed_result['updated_at'].isoformat()
            processed_results.append(processed_result)

        return [TaskResponse.model_validate(result) for result in processed_results]

    def get(self, task_id: str) -> Optional[TaskResponse]:
        """Get a single task by ID.

        Args:
            task_id: The task ID to retrieve

        Returns:
            TaskResponse model or None if not found

        Example:
            task = ocean.tasks.get("Task_35")
        """
        results = self.query(task_id=task_id, limit=1)
        return results[0] if results else None

    def count(self, **kwargs) -> int:
        """Count tasks matching filters.

        Args:
            **kwargs: Same parameters as query()

        Returns:
            Integer count
        """
        where_clauses = []

        if kwargs.get("task_id"):
            where_clauses.append(f"task_id = '{kwargs['task_id']}'")
        if kwargs.get("source"):
            where_clauses.append(f"source = '{kwargs['source']}'")
        # Note: split column may not exist in all deployments
        if kwargs.get("split") and kwargs.get("split") != "train":
            where_clauses.append(f"split = '{kwargs['split']}'")
        if kwargs.get("filter"):
            where_clauses.append(kwargs["filter"])

        query = "SELECT COUNT(*) as count FROM benchmark_test_cases"

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        result = self.db.execute(query)
        return result[0]["count"] if result else 0
