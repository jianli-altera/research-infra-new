"""Task queries (Layer 2) - Domain-specific query interface."""

from pathlib import Path
from typing import List, Optional

from fundamental_ocean.db.database import Database
from fundamental_ocean.models import TaskResponse, TaskStatus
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
        include_inactive: bool = False,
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
            include_inactive: If False (default), only return ACTIVE tasks. If True, return both ACTIVE and INACTIVE tasks.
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

            # Include inactive tasks
            tasks = ocean.tasks.query(
                include_inactive=True,
                limit=100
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

        # Filter by status (default: only ACTIVE tasks)
        if not include_inactive:
            where_clauses.append("status = %s")
            params.append(TaskStatus.ACTIVE.value)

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

    def get(
        self, task_id: str, include_inactive: bool = False
    ) -> Optional[TaskResponse]:
        """Get a single task by ID.

        Args:
            task_id: The task ID to retrieve
            include_inactive: If False (default), only return ACTIVE tasks. If True, return task regardless of status.

        Returns:
            TaskResponse model or None if not found

        Example:
            task = ocean.tasks.get("Task_35")

            # Get task even if inactive
            task = ocean.tasks.get("Task_35", include_inactive=True)
        """
        results = self.query(
            task_id=task_id, include_inactive=include_inactive, limit=1
        )
        return results[0] if results else None

    def query_by_tags(
        self,
        *,
        tags: List[str],
        require_all: bool = False,
        task_id: Optional[str] = None,
        source: Optional[str] = None,
        split: Optional[str] = None,
        include_inactive: bool = False,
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
            include_inactive: If False (default), only return ACTIVE tasks. If True, return both ACTIVE and INACTIVE tasks.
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

        # Filter by status (default: only ACTIVE tasks)
        if not include_inactive:
            where_clauses.append("status = %s")
            params.append(TaskStatus.ACTIVE.value)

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

    def get_by_uuid(
        self,
        uuid: str,
        include_inactive: bool = False,
    ) -> Optional[TaskResponse]:
        """Get a single task by UUID.

        Args:
            uuid: The task UUID to retrieve
            include_inactive: If False (default), only return ACTIVE tasks. If True, return task regardless of status.

        Returns:
            TaskResponse model or None if not found

        Example:
            task = ocean.tasks.get_by_uuid("123e4567-e89b-12d3-a456-426614174000")
        """
        where_clauses = ["uuid = %s"]
        params = [uuid]

        # Filter by status (default: only ACTIVE tasks)
        if not include_inactive:
            where_clauses.append("status = %s")
            params.append(TaskStatus.ACTIVE.value)

        query = (
            """
        SELECT *
        FROM benchmark_test_cases
        WHERE """
            + " AND ".join(where_clauses)
            + """
        LIMIT 1
        """
        )

        results = self.db.execute(query, tuple(params))

        if not results:
            return None

        # Convert datetime objects to strings for Pydantic validation
        result_dict = dict(results[0])
        return TaskResponse.model_validate(result_dict)

    def create(
        self,
        *,
        task_id: str,
        description: str,
        tags: Optional[List[str]] = None,
        source: Optional[str] = None,
        split: Optional[str] = None,
        initial_files: Optional[List[str]] = None,
        reference_data_files: Optional[List[str]] = None,
        golden_files: Optional[List[str]] = None,
        extracted_ranges: Optional[List[str]] = None,
        golden_query_hash: Optional[str] = None,
        golden_query: Optional[str] = None,
        golden_diff: Optional[str] = None,
        metadata: Optional[dict] = None,
        verifiers_dict: Optional[dict] = None,
        supplementary_files: Optional[List[str]] = None,
        verification_script_path: Optional[str] = None,
    ) -> TaskResponse:
        """Create a new benchmark task.

        Args:
            task_id: The task ID (e.g., "Task_35")
            description: Task description/user query
            tags: List of tags for categorization
            source: Task source (e.g., "longcut", "shortcut")
            split: Data split ("train", "test", "val")
            initial_files: List of initial input file URLs
            reference_data_files: List of reference/expected output file URLs
            golden_files: List of golden files for verification
            extracted_ranges: List of extracted ranges from files
            golden_query_hash: Hash of golden query
            golden_query: Golden query string
            golden_diff: Golden diff string
            metadata: Additional task metadata
            verifiers_dict: Verifier configuration
            supplementary_files: Additional supplementary files
            verification_script_path: Path to verification script

        Returns:
            TaskResponse model of the created task

        Example:
            task = ocean.tasks.create(
                task_id="Task_123",
                description="Create a pivot table",
                tags=["spreadsheet", "pivot"],
                source="shortcut",
                split="train"
            )
        """
        import json

        # Build INSERT query with all fields
        # Note: Use actual database column names (initial_file, reference_file)
        # golden_file column doesn't exist in database - skip it
        query = """
        INSERT INTO benchmark_test_cases (
            task_id, user_query, tags, source, split,
            initial_file, reference_file,
            extracted_ranges, golden_query_hash, golden_query, golden_diff,
            metadata, verifiers_dict, supplementary_files, verification_script_path,
            status, created_at, updated_at
        ) VALUES (
            %s, %s, %s, %s, %s,
            %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, NOW(), NOW()
        )
        RETURNING *
        """

        # Prepare parameters (skip golden_files since column doesn't exist)
        # Note: initial_file and reference_file are TEXT columns - store as JSON string
        # tags, metadata, verifiers_dict are JSONB - also store as JSON
        # supplementary_files is TEXT[] - pass as list
        params = (
            task_id,
            description,
            json.dumps(tags) if tags else None,
            source,
            split,
            json.dumps(initial_files) if initial_files else None,
            json.dumps(reference_data_files) if reference_data_files else None,
            json.dumps(extracted_ranges) if extracted_ranges else None,
            golden_query_hash,
            golden_query,
            golden_diff,
            json.dumps(metadata) if metadata else None,
            json.dumps(verifiers_dict) if verifiers_dict else None,
            supplementary_files,  # TEXT[] - pass as list, psycopg2 will handle it
            verification_script_path,
            TaskStatus.ACTIVE.value,
        )

        result = self.db.execute(query, params)

        if not result:
            raise Exception("Failed to create task")

        # Convert result to TaskResponse
        result_dict = dict(result[0])
        return TaskResponse.model_validate(result_dict)

    def update(
        self,
        task_id: str,
        *,
        description: Optional[str] = None,
        tags: Optional[List[str]] = None,
        source: Optional[str] = None,
        split: Optional[str] = None,
        initial_files: Optional[List[str]] = None,
        reference_data_files: Optional[List[str]] = None,
        golden_files: Optional[List[str]] = None,
        extracted_ranges: Optional[List[str]] = None,
        golden_query_hash: Optional[str] = None,
        golden_query: Optional[str] = None,
        golden_diff: Optional[str] = None,
        metadata: Optional[dict] = None,
        verifiers_dict: Optional[dict] = None,
        supplementary_files: Optional[List[str]] = None,
        verification_script_path: Optional[str] = None,
    ) -> Optional[TaskResponse]:
        """Update an existing benchmark task.

        Only updates fields that are explicitly provided (not None).
        Always updates the most recent ACTIVE task with the given task_id.

        Args:
            task_id: The task ID to update
            description: Task description/user query
            tags: List of tags for categorization
            source: Task source (e.g., "longcut", "shortcut")
            split: Data split ("train", "test", "val")
            initial_files: List of initial input file URLs
            reference_data_files: List of reference/expected output file URLs
            golden_files: List of golden files for verification
            extracted_ranges: List of extracted ranges from files
            golden_query_hash: Hash of golden query
            golden_query: Golden query string
            golden_diff: Golden diff string
            metadata: Additional task metadata
            verifiers_dict: Verifier configuration
            supplementary_files: Additional supplementary files
            verification_script_path: Path to verification script

        Returns:
            TaskResponse model of the updated task, or None if not found

        Example:
            # Update description and tags
            task = ocean.tasks.update(
                "Task_35",
                description="Updated description",
                tags=["spreadsheet", "advanced"]
            )

            # Update metadata only
            task = ocean.tasks.update(
                "Task_35",
                metadata={"difficulty": "hard"}
            )
        """
        import json

        # Get the current ACTIVE task first
        current_task = self.get(task_id, include_inactive=False)
        if not current_task:
            return None

        # Build UPDATE query dynamically for provided fields
        update_fields = []
        params = []

        if description is not None:
            update_fields.append("user_query = %s")
            params.append(description)
        if tags is not None:
            update_fields.append("tags = %s")
            params.append(json.dumps(tags))
        if source is not None:
            update_fields.append("source = %s")
            params.append(source)
        if split is not None:
            update_fields.append("split = %s")
            params.append(split)
        if initial_files is not None:
            update_fields.append("initial_file = %s")
            params.append(json.dumps(initial_files))
        if reference_data_files is not None:
            update_fields.append("reference_file = %s")
            params.append(json.dumps(reference_data_files))
        # Skip golden_files - column doesn't exist in database
        if extracted_ranges is not None:
            update_fields.append("extracted_ranges = %s")
            params.append(json.dumps(extracted_ranges))
        if golden_query_hash is not None:
            update_fields.append("golden_query_hash = %s")
            params.append(golden_query_hash)
        if golden_query is not None:
            update_fields.append("golden_query = %s")
            params.append(golden_query)
        if golden_diff is not None:
            update_fields.append("golden_diff = %s")
            params.append(golden_diff)
        if metadata is not None:
            update_fields.append("metadata = %s")
            params.append(json.dumps(metadata))
        if verifiers_dict is not None:
            update_fields.append("verifiers_dict = %s")
            params.append(json.dumps(verifiers_dict))
        if supplementary_files is not None:
            update_fields.append("supplementary_files = %s")
            params.append(
                supplementary_files
            )  # TEXT[] - pass as list, psycopg2 will handle it
        if verification_script_path is not None:
            update_fields.append("verification_script_path = %s")
            params.append(verification_script_path)

        if not update_fields:
            # No fields to update, return current task
            return current_task

        # Always update updated_at
        update_fields.append("updated_at = NOW()")

        # Build and execute query
        query = f"""
        UPDATE benchmark_test_cases
        SET {", ".join(update_fields)}
        WHERE uuid = %s
        RETURNING *
        """

        params.append(current_task.uuid)

        result = self.db.execute(query, tuple(params))

        if not result:
            return None

        # Convert result to TaskResponse
        result_dict = dict(result[0])
        return TaskResponse.model_validate(result_dict)

    def update_status(
        self,
        task_id: str,
        status: TaskStatus,
    ) -> bool:
        """Update task status (soft delete/restore).

        Args:
            task_id: The task ID to update
            status: New status (TaskStatus.ACTIVE or TaskStatus.INACTIVE)

        Returns:
            True if update succeeded, False otherwise

        Example:
            # Soft delete a task
            ocean.tasks.update_status("Task_35", TaskStatus.INACTIVE)

            # Restore a task
            ocean.tasks.update_status("Task_35", TaskStatus.ACTIVE)
        """
        query = """
        UPDATE benchmark_test_cases
        SET status = %s, updated_at = NOW()
        WHERE task_id = %s AND status = 'ACTIVE'
        """

        try:
            self.db.execute(query, (status.value, task_id))
            return True
        except Exception:
            return False
