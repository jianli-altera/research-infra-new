"""Task queries (Layer 2) - Domain-specific query interface."""

from pathlib import Path
from typing import List, Optional

from fundamental_ocean.db.database import Database
from fundamental_ocean.models import TaskResponse
from fundamental_ocean.utils.file_downloader import download_task_files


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
        offset: Optional[int] = None,
        download_files: bool = False,
        output_dir: Optional[str] = None,
    ) -> List[TaskResponse]:
        """Query benchmark tasks.

        Args:
            task_id: Filter by specific task ID
            source: Filter by source (e.g., "longcut", "shortcut")
            split: Filter by data split ("train", "test", "val")
            filter: Raw SQL WHERE clause (escape hatch)
            limit: Maximum number of results
            offset: Number of results to skip (for pagination)
            download_files: If True, download initial and reference files
            output_dir: Directory to save downloaded files (default: ./task_files/)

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

            # Download files for tasks
            tasks = ocean.tasks.query(
                task_id="Task_35",
                download_files=True,
                output_dir="./downloads/"
            )
        """
        where_clauses = []
        params = []

        if task_id:
            where_clauses.append("task_id = %s")
            params.append(task_id)
        if source:
            where_clauses.append("source = %s")
            params.append(source)
        # Note: split column may not exist in all deployments
        # Only add if explicitly filtering by it
        if split and split != "train":  # Don't filter if using default
            where_clauses.append("split = %s")
            params.append(split)
        if filter:
            # WARNING: filter is an escape hatch - use with trusted input only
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
            # Validate and sanitize limit
            limit = int(limit)
            limit = max(1, min(limit, 10000))
            query += " LIMIT %s"
            params.append(limit)

        if offset:
            # Validate and sanitize offset
            offset = int(offset)
            offset = max(0, offset)
            query += " OFFSET %s"
            params.append(offset)

        results = self.db.execute(query, tuple(params))

        # Convert datetime objects to strings for Pydantic validation
        processed_results = []
        for result in results:
            processed_results.append(dict(result))

        task_responses = [
            TaskResponse.model_validate(result) for result in processed_results
        ]

        # Download files if requested
        if download_files:
            base_output_dir = Path(output_dir) if output_dir else Path("./task_files")
            base_output_dir.mkdir(parents=True, exist_ok=True)

            print(
                f"\n📥 Downloading files for {len(task_responses)} task(s) to {base_output_dir.absolute()}"
            )

            for i, task in enumerate(task_responses, 1):
                print(f"\n[{i}/{len(task_responses)}] Task: {task.task_id}")

                # Get initial_files and reference_files from raw results
                # (These are the actual column names in the database)
                raw_result = processed_results[i - 1]
                initial_file = raw_result.get("initial_file") or []
                reference_file = raw_result.get("reference_file") or []

                if not initial_file and not reference_file:
                    print("  ⚠️  No files to download for this task")
                    continue

                download_task_files(
                    task_id=task.task_id,
                    initial_file=initial_file,
                    reference_file=reference_file,
                    output_dir=base_output_dir,
                    verbose=True,
                )

            print(
                f"\n✅ Download complete! Files saved to {base_output_dir.absolute()}"
            )

        return task_responses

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

    def query_by_tags(
        self,
        *,
        tags: List[str],
        require_all: bool = False,
        task_id: Optional[str] = None,
        source: Optional[str] = None,
        split: Optional[str] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        download_files: bool = False,
        output_dir: Optional[str] = None,
    ) -> List[TaskResponse]:
        """Query benchmark tasks by tags.

        Args:
            tags: List of tags to filter by
            require_all: If True, task must have ALL tags (AND logic).
                        If False, task must have ANY tag (OR logic).
            task_id: Filter by specific task ID
            source: Filter by source (e.g., "longcut", "shortcut")
            split: Filter by data split ("train", "test", "val")
            limit: Maximum number of results
            offset: Number of results to skip (for pagination)
            download_files: If True, download initial and reference files
            output_dir: Directory to save downloaded files (default: ./task_files/)

        Returns:
            List of TaskResponse models

        Example:
            # Find tasks with ANY of the specified tags (OR logic)
            tasks = ocean.tasks.query_by_tags(
                tags=["spreadsheet", "difficult"],
                limit=100
            )

            # Find tasks with ALL specified tags (AND logic)
            tasks = ocean.tasks.query_by_tags(
                tags=["spreadsheet", "difficult"],
                require_all=True,
                limit=100
            )

            # Combine with other filters
            tasks = ocean.tasks.query_by_tags(
                tags=["spreadsheet"],
                split="train",
                limit=50
            )
        """
        if not tags:
            return []

        where_clauses = []
        params = []

        # Build tag filter
        if require_all:
            # AND logic: task must have ALL tags
            tag_conditions = []
            for tag in tags:
                tag_conditions.append(
                    "EXISTS (SELECT 1 FROM jsonb_array_elements_text(tags) AS tag WHERE tag = %s)"
                )
                params.append(tag)
            where_clauses.append("(" + " AND ".join(tag_conditions) + ")")
        else:
            # OR logic: task must have ANY tag using PostgreSQL ANY operator
            where_clauses.append(
                "EXISTS (SELECT 1 FROM jsonb_array_elements_text(tags) AS tag WHERE tag = ANY(%s))"
            )
            params.append(tags)

        # Add other filters
        if task_id:
            where_clauses.append("task_id = %s")
            params.append(task_id)
        if source:
            where_clauses.append("source = %s")
            params.append(source)
        if split and split != "train":
            where_clauses.append("split = %s")
            params.append(split)

        # Build query
        query = """
        SELECT *
        FROM benchmark_test_cases
        """

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        query += " ORDER BY created_at DESC"

        if limit:
            # Validate and sanitize limit
            limit = int(limit)
            limit = max(1, min(limit, 10000))
            query += " LIMIT %s"
            params.append(limit)

        if offset:
            # Validate and sanitize offset
            offset = int(offset)
            offset = max(0, offset)
            query += " OFFSET %s"
            params.append(offset)

        results = self.db.execute(query, tuple(params))

        # Convert datetime objects to strings for Pydantic validation
        processed_results = []
        for result in results:
            processed_results.append(dict(result))

        task_responses = [
            TaskResponse.model_validate(result) for result in processed_results
        ]

        # Download files if requested
        if download_files:
            base_output_dir = Path(output_dir) if output_dir else Path("./task_files")
            base_output_dir.mkdir(parents=True, exist_ok=True)

            print(
                f"\n📥 Downloading files for {len(task_responses)} task(s) to {base_output_dir.absolute()}"
            )

            for i, task in enumerate(task_responses, 1):
                print(f"\n[{i}/{len(task_responses)}] Task: {task.task_id}")

                # Get initial_files and reference_files from raw results
                # (These are the actual column names in the database)
                raw_result = processed_results[i - 1]
                initial_files = raw_result.get("initial_file") or []
                reference_files = raw_result.get("reference_file") or []

                if not initial_files and not reference_files:
                    print("  ⚠️  No files to download for this task")
                    continue

                download_task_files(
                    task_id=task.task_id,
                    initial_files=initial_files,
                    reference_files=reference_files,
                    output_dir=base_output_dir,
                    verbose=True,
                )

            print(
                f"\n✅ Download complete! Files saved to {base_output_dir.absolute()}"
            )

        return task_responses

    def count_by_tags(
        self,
        *,
        tags: List[str],
        require_all: bool = False,
        task_id: Optional[str] = None,
        source: Optional[str] = None,
        split: Optional[str] = None,
    ) -> int:
        """Count tasks matching tag filters.

        Args:
            tags: List of tags to filter by
            require_all: If True, task must have ALL tags (AND logic).
                        If False, task must have ANY tag (OR logic).
            task_id: Filter by specific task ID
            source: Filter by source (e.g., "longcut", "shortcut")
            split: Filter by data split ("train", "test", "val")

        Returns:
            Integer count

        Example:
            # Count tasks with ANY of the specified tags
            count = ocean.tasks.count_by_tags(tags=["spreadsheet", "difficult"])

            # Count tasks with ALL specified tags
            count = ocean.tasks.count_by_tags(
                tags=["spreadsheet", "difficult"],
                require_all=True
            )
        """
        if not tags:
            return 0

        where_clauses = []
        params = []

        # Build tag filter
        if require_all:
            # AND logic: task must have ALL tags
            tag_conditions = []
            for tag in tags:
                tag_conditions.append(
                    "EXISTS (SELECT 1 FROM jsonb_array_elements_text(tags) AS tag WHERE tag = %s)"
                )
                params.append(tag)
            where_clauses.append("(" + " AND ".join(tag_conditions) + ")")
        else:
            # OR logic: task must have ANY tag using PostgreSQL ANY operator
            where_clauses.append(
                "EXISTS (SELECT 1 FROM jsonb_array_elements_text(tags) AS tag WHERE tag = ANY(%s))"
            )
            params.append(tags)

        # Add other filters
        if task_id:
            where_clauses.append("task_id = %s")
            params.append(task_id)
        if source:
            where_clauses.append("source = %s")
            params.append(source)
        if split and split != "train":
            where_clauses.append("split = %s")
            params.append(split)

        query = "SELECT COUNT(*) as count FROM benchmark_test_cases"

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        result = self.db.execute(query, tuple(params))
        return result[0]["count"] if result else 0

    def count(self, **kwargs) -> int:
        """Count tasks matching filters.

        Args:
            **kwargs: Same parameters as query()

        Returns:
            Integer count
        """
        where_clauses = []
        params = []

        if kwargs.get("task_id"):
            where_clauses.append("task_id = %s")
            params.append(kwargs["task_id"])
        if kwargs.get("source"):
            where_clauses.append("source = %s")
            params.append(kwargs["source"])
        # Note: split column may not exist in all deployments
        if kwargs.get("split") and kwargs.get("split") != "train":
            where_clauses.append("split = %s")
            params.append(kwargs["split"])
        if kwargs.get("filter"):
            # WARNING: filter is an escape hatch - use with trusted input only
            where_clauses.append(kwargs["filter"])

        query = "SELECT COUNT(*) as count FROM benchmark_test_cases"

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        result = self.db.execute(query, tuple(params))
        return result[0]["count"] if result else 0
