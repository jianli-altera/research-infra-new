"""Execution Analysis queries (Layer 2) - Domain-specific query interface."""

from typing import List, Optional, Dict, Any
from datetime import datetime

from fundamental_ocean.db.database import Database
from fundamental_ocean.db.helpers.model_converter import convert_execution_analyses
from fundamental_ocean.models import ExecutionAnalysis, ExecutionAnalysisResponse


class ExecutionAnalysisQueries:
    """Query interface for execution analysis.

    This is Layer 2 of the Ocean SDK - provides domain-specific queries
    with common filters as parameters.
    """

    def __init__(self, db: Database):
        """Initialize with database connection.

        Args:
            db: Database instance
        """
        self.db = db

    def upsert(
        self,
        analysis: str,
        benchmark_run_id: str = None,
        task_id: str = None,
        trace_ids: list[str] = None,
    ) -> ExecutionAnalysisResponse:
        """Create a new execution analysis or update if it already exists.

        Args:
            analysis: Analysis content
            benchmark_run_id: Benchmark run ID
            task_id: Task ID
            trace_ids: Trace IDs

        Returns:
            Created or updated ExecutionAnalysisResponse with generated timestamps

        Example:
            created = ocean.analyses.create(
                analysis="This execution shows...",
                benchmark_run_id="benchmark_123",
                task_id="Task_35"
            )
        """
        # Validate that we have the required identifiers
        if not benchmark_run_id:
            raise ValueError("benchmark_run_id is required for all analyses")

        # Support three types of analyses:
        # - Summary: benchmark_run_id only (task_id NULL, trace_ids NULL)
        # - Task-level: benchmark_run_id + task_id (trace_ids NULL)
        # - Trace-level: benchmark_run_id + task_id + trace_ids (all three set)

        # Check if a row already exists
        existing = self.get(
            benchmark_run_id=benchmark_run_id, task_id=task_id, trace_ids=trace_ids
        )

        if existing:
            # Update existing row
            existing.analysis = analysis
            return self.update(existing)
        else:
            # Insert new row
            import json

            query = """
            INSERT INTO execution_analysis (
                benchmark_run_id, task_id, trace_ids, analysis
            ) VALUES (%s, %s, %s::jsonb, %s)
            RETURNING benchmark_run_id, task_id, trace_ids, created_at, updated_at, analysis
            """

            params = (
                benchmark_run_id,
                task_id,
                json.dumps(trace_ids) if trace_ids else None,
                analysis,
            )

            try:
                result = self.db.execute(query, params)

                if not result or len(result) == 0:
                    raise RuntimeError("Failed to create execution analysis")

                # Use convert_execution_analyses to create the model
                execution_analysis = convert_execution_analyses(result)[0]

                return execution_analysis
            except Exception as e:
                # Check if this is a unique constraint violation
                error_msg = str(e).lower()
                if "unique" in error_msg or "duplicate" in error_msg:
                    # Row was created between our check and insert - try to get it and update
                    existing = self.get(
                        benchmark_run_id=benchmark_run_id,
                        task_id=task_id,
                        trace_ids=trace_ids,
                    )

                    if existing:
                        existing.analysis = analysis
                        return self.update(existing)
                    else:
                        raise RuntimeError(
                            f"Unique constraint violation occurred but could not find existing row: {e}"
                        )
                else:
                    raise RuntimeError(f"Failed to create execution analysis: {e}")

    def update(self, analysis: ExecutionAnalysis) -> ExecutionAnalysisResponse:
        """Update an existing execution analysis.

        Args:
            analysis: ExecutionAnalysis model with updated data

        Returns:
            Updated ExecutionAnalysisResponse

        Example:
            analysis.analysis = "Updated analysis content"
            updated = ocean.analyses.update(analysis)
        """
        # Build WHERE clause dynamically to handle NULLs correctly
        where_parts = []
        params = [analysis.analysis]

        # benchmark_run_id
        if analysis.benchmark_run_id is not None:
            where_parts.append("benchmark_run_id = %s")
            params.append(analysis.benchmark_run_id)
        else:
            where_parts.append("benchmark_run_id IS NULL")

        # task_id
        if analysis.task_id is not None:
            where_parts.append("task_id = %s")
            params.append(analysis.task_id)
        else:
            where_parts.append("task_id IS NULL")

        # trace_ids
        if analysis.trace_ids is not None:
            import json

            where_parts.append("trace_ids = %s::jsonb")
            params.append(json.dumps(analysis.trace_ids))
        else:
            where_parts.append("trace_ids IS NULL")

        where_clause = " AND ".join(where_parts)

        query = f"""
        UPDATE execution_analysis
        SET
            analysis = %s,
            updated_at = NOW()
        WHERE {where_clause}
        RETURNING benchmark_run_id, task_id, trace_ids, created_at, updated_at, analysis
        """

        result = self.db.execute(query, tuple(params))

        if not result:
            raise ValueError(f"Execution analysis not found for update")

        # Use convert_execution_analyses to create the updated model
        execution_analysis = convert_execution_analyses(result)[0]
        return execution_analysis

    def query(
        self,
        *,
        benchmark_run_id: Optional[str] = None,
        task_id: Optional[str] = None,
        trace_ids: Optional[list[str]] = None,
        created_after: Optional[datetime] = None,
        created_before: Optional[datetime] = None,
        updated_after: Optional[datetime] = None,
        updated_before: Optional[datetime] = None,
        filter: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[ExecutionAnalysisResponse]:
        """Query execution analyses with common filters.

        Args:
            benchmark_run_id: Filter by benchmark run ID
            task_id: Filter by task ID
            trace_ids: Filter by trace IDs
            created_after: Filter analyses created after this datetime
            created_before: Filter analyses created before this datetime
            updated_after: Filter analyses updated after this datetime
            updated_before: Filter analyses updated before this datetime
            filter: Raw SQL WHERE clause (escape hatch)
            limit: Maximum number of results

        Returns:
            List of ExecutionAnalysisResponse models

        Example:
            analyses = ocean.analyses.query(
                benchmark_run_id="benchmark_123",
                created_after=datetime.now() - timedelta(days=7),
                limit=50
            )
        """
        where_clauses = []
        params = []

        # Only add filters if parameters are explicitly provided
        # Don't add IS NULL clauses when parameters are omitted (None)
        if benchmark_run_id is not None:
            where_clauses.append("benchmark_run_id = %s")
            params.append(benchmark_run_id)

        if task_id is not None:
            where_clauses.append("task_id = %s")
            params.append(task_id)

        if trace_ids is not None:
            import json

            # Use exact equality for trace_ids when checking for existing rows
            where_clauses.append("trace_ids = %s::jsonb")
            params.append(json.dumps(trace_ids))

        if created_after:
            where_clauses.append("created_at >= %s")
            params.append(created_after)

        if created_before:
            where_clauses.append("created_at <= %s")
            params.append(created_before)

        if updated_after:
            where_clauses.append("updated_at >= %s")
            params.append(updated_after)

        if updated_before:
            where_clauses.append("updated_at <= %s")
            params.append(updated_before)

        if filter:
            # WARNING: filter is an escape hatch - use with trusted input only
            where_clauses.append(filter)

        # Build query
        query = """
        SELECT benchmark_run_id, task_id, trace_ids,
               created_at, updated_at, analysis
        FROM execution_analysis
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

        results = self.db.execute(query, tuple(params))

        return convert_execution_analyses(results)

    def get(
        self,
        benchmark_run_id: str = None,
        task_id: str = None,
        trace_ids: list[str] = None,
    ) -> Optional[ExecutionAnalysisResponse]:
        """Get a single execution analysis by natural keys.

        Args:
            benchmark_run_id: The benchmark run ID
            task_id: The task ID (optional, for benchmark executions)
            trace_ids: The trace IDs (optional, for user executions)

        Returns:
            ExecutionAnalysis model or None if not found

        Example:
            # Get task analysis (trace_ids should be NULL)
            analysis = ocean.analyses.get("benchmark_123", task_id="Task_35")

            # Get summary analysis (task_id and trace_ids should be NULL)
            analysis = ocean.analyses.get("benchmark_123", task_id=None)

            # Get trace analysis
            analysis = ocean.analyses.get("benchmark_123", task_id="Task_35", trace_ids=["trace_456"])
        """
        if not benchmark_run_id:
            raise ValueError("benchmark_run_id is required")

        # Build custom filter to handle NULL checks properly
        # We need to explicitly check for NULL when task_id or trace_ids are None
        filters = []

        # For task analysis: task_id is set, trace_ids should be NULL
        if task_id is not None and trace_ids is None:
            filters.append("trace_ids IS NULL")

        # For summary analysis: task_id is None, trace_ids is None
        elif task_id is None and trace_ids is None:
            filters.append("task_id IS NULL AND trace_ids IS NULL")

        # For trace analysis: both task_id and trace_ids are set
        # (will be handled by query parameters)

        filter_clause = " AND ".join(filters) if filters else None

        results = self.query(
            benchmark_run_id=benchmark_run_id,
            task_id=task_id if task_id is not None else None,
            trace_ids=trace_ids,
            filter=filter_clause,
            limit=1,
        )

        return results[0] if results else None

    def get_all_by_benchmark_run(
        self, benchmark_run_id: str
    ) -> List[ExecutionAnalysisResponse]:
        """Get all analyses for a specific benchmark run.

        Args:
            benchmark_run_id: The benchmark run ID

        Returns:
            List of ExecutionAnalysis models

        Example:
            analyses = ocean.analyses.get_by_benchmark_run("benchmark_123")
        """
        query = """
        SELECT benchmark_run_id, task_id, trace_ids,
               created_at, updated_at, analysis
        FROM execution_analysis
        WHERE benchmark_run_id = %s
        """
        results = self.db.execute(query, (benchmark_run_id,))

        return convert_execution_analyses(results)

    def get_all_by_task(self, task_id: str) -> List[ExecutionAnalysisResponse]:
        """Get all analyses for a specific task.

        Args:
            task_id: The task ID

        Returns:
            List of ExecutionAnalysis models

        Example:
            analyses = ocean.analyses.get_by_task("Task_35")
        """
        query = """
        SELECT benchmark_run_id, task_id, trace_ids,
               created_at, updated_at, analysis
        FROM execution_analysis
        WHERE task_id = %s
        """
        results = self.db.execute(query, (task_id,))

        return convert_execution_analyses(results)

    def get_all_by_traces(
        self, trace_ids: list[str]
    ) -> List[ExecutionAnalysisResponse]:
        """Get all analyses for a specific traces.

        Args:
            trace_ids: The trace IDs

        Returns:
            List of ExecutionAnalysis models

        Example:
            analyses = ocean.analyses.get_by_traces(["trace_123"])
        """
        query = """
        SELECT benchmark_run_id, task_id, trace_ids,
               created_at, updated_at, analysis
        FROM execution_analysis
        WHERE trace_ids @> '\"{trace_ids}\"'::jsonb
        """
        results = self.db.execute(query, (trace_ids,))

        return convert_execution_analyses(results)

    def count(self, **kwargs) -> int:
        """Count execution analyses matching filters.

        Args:
            **kwargs: Same parameters as query()

        Returns:
            Integer count

        Example:
            total = ocean.analyses.count(
                benchmark_run_id="benchmark_123",
                created_after=datetime.now() - timedelta(days=7)
            )
        """
        where_clauses = []
        params = []

        if kwargs.get("benchmark_run_id"):
            where_clauses.append("benchmark_run_id = %s")
            params.append(kwargs["benchmark_run_id"])

        if kwargs.get("task_id"):
            where_clauses.append("task_id = %s")
            params.append(kwargs["task_id"])

        if kwargs.get("trace_ids"):
            where_clauses.append("trace_ids @> %s::jsonb")
            import json

            params.append(json.dumps(kwargs["trace_ids"]))

        if kwargs.get("created_after"):
            where_clauses.append("created_at >= %s")
            params.append(kwargs["created_after"])

        if kwargs.get("created_before"):
            where_clauses.append("created_at <= %s")
            params.append(kwargs["created_before"])

        if kwargs.get("updated_after"):
            where_clauses.append("updated_at >= %s")
            params.append(kwargs["updated_after"])

        if kwargs.get("updated_before"):
            where_clauses.append("updated_at <= %s")
            params.append(kwargs["updated_before"])

        if kwargs.get("filter"):
            # WARNING: filter is an escape hatch - use with trusted input only
            where_clauses.append(kwargs["filter"])

        query = "SELECT COUNT(*) as count FROM execution_analysis"

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        result = self.db.execute(query, tuple(params))
        return result[0]["count"] if result else 0

    def list_recent(
        self,
        *,
        hours: Optional[int] = 24,
        limit: Optional[int] = None,
    ) -> List[ExecutionAnalysisResponse]:
        """List recent execution analyses.

        Args:
            hours: Number of hours to look back (default: 24)
            limit: Maximum number of results

        Returns:
            List of ExecutionAnalysisResponse models

        Example:
            recent = ocean.analyses.list_recent(hours=168, limit=100)  # Last week
        """
        from datetime import datetime, timedelta

        # Calculate the start date based on hours parameter
        start_date = datetime.now() - timedelta(hours=hours)

        return self.query(created_after=start_date, limit=limit)
