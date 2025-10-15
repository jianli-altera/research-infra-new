"""Execution Analysis queries (Layer 2) - Domain-specific query interface."""

from typing import List, Optional, Dict, Any
from datetime import datetime

from fundamental_ocean.db.database import Database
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

    def _convert_datetime_fields(self, result: dict) -> dict:
        """Convert datetime fields to ISO format strings for Pydantic validation.

        Args:
            result: Dictionary containing database result with potential datetime fields

        Returns:
            Dictionary with datetime fields converted to ISO format strings
        """
        processed_result = dict(result)

        # Convert datetime fields to ISO format strings
        if processed_result.get('created_at') and hasattr(processed_result['created_at'], 'isoformat'):
            processed_result['created_at'] = processed_result['created_at'].isoformat()
        if processed_result.get('updated_at') and hasattr(processed_result['updated_at'], 'isoformat'):
            processed_result['updated_at'] = processed_result['updated_at'].isoformat()

        return processed_result

    def _process_query_results(self, results: list) -> List[ExecutionAnalysisResponse]:
        """Process database query results by converting datetime fields and creating ExecutionAnalysisResponse objects.

        Args:
            results: List of database result dictionaries

        Returns:
            List of ExecutionAnalysisResponse objects
        """
        processed_results = []
        for result in results:
            processed_result = self._convert_datetime_fields(result)
            processed_results.append(processed_result)

        return [ExecutionAnalysisResponse.model_validate(result) for result in processed_results]

    def upsert(self, analysis: str, benchmark_run_id: str = None, task_id: str = None, trace_ids: list[str] = None) -> ExecutionAnalysisResponse:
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
        if not benchmark_run_id and (not trace_ids or len(trace_ids) == 0):
            raise ValueError("Must specify either benchmark_run_id or trace_ids")

        if benchmark_run_id and (trace_ids and len(trace_ids) > 0):
            raise ValueError("Cannot specify both benchmark_run_id and trace_ids")

        # Check if a row already exists
        existing = self.get(benchmark_run_id=benchmark_run_id, task_id=task_id, trace_ids=trace_ids)

        if existing:
            # Update existing row
            existing.analysis = analysis
            return self.update(existing)
        else:
            # Insert new row
            query = """
            INSERT INTO execution_analysis (
                benchmark_run_id, task_id, trace_ids, analysis
            ) VALUES (%s, %s, %s, %s)
            RETURNING created_at, updated_at
            """

            params = (
                benchmark_run_id,
                task_id,
                trace_ids,
                analysis
            )

            try:
                result = self.db.execute(query, params)

                if not result or len(result) == 0:
                    raise RuntimeError("Failed to create execution analysis")

                # Create ExecutionAnalysis object with the generated timestamps
                row = result[0]
                processed_row = self._convert_datetime_fields(row)
                execution_analysis = ExecutionAnalysisResponse(
                    benchmark_run_id=benchmark_run_id,
                    task_id=task_id,
                    trace_ids=trace_ids,
                    analysis=analysis,
                    created_at=processed_row["created_at"],
                    updated_at=processed_row["updated_at"]
                )
                print(f"Execution analysis: {execution_analysis}")

                return execution_analysis
            except Exception as e:
                # Check if this is a unique constraint violation
                error_msg = str(e).lower()
                if "unique" in error_msg or "duplicate" in error_msg:
                    # Row was created between our check and insert - try to get it and update
                    existing = self.get(benchmark_run_id=benchmark_run_id, task_id=task_id, trace_ids=trace_ids)

                    if existing:
                        existing.analysis = analysis
                        return self.update(existing)
                    else:
                        raise RuntimeError(f"Unique constraint violation occurred but could not find existing row: {e}")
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
        # Determine which identifier to use for the WHERE clause
        query = """
        UPDATE execution_analysis
        SET
            analysis = %s,
            updated_at = NOW()
        WHERE benchmark_run_id = %s AND task_id = %s AND trace_ids = %s
        RETURNING created_at, updated_at
        """
        params = (
            analysis.analysis,
            analysis.benchmark_run_id,
            analysis.task_id,
            analysis.trace_ids,
        )

        result = self.db.execute(query, params)

        if not result:
            raise ValueError(f"Execution analysis not found for update")

        # Update the analysis with the new timestamps
        processed_result = self._convert_datetime_fields(result[0])
        analysis.created_at = processed_result["created_at"]
        analysis.updated_at = processed_result["updated_at"]

        return ExecutionAnalysisResponse.model_validate(analysis)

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

        if benchmark_run_id:
            where_clauses.append(f"benchmark_run_id = '{benchmark_run_id}'")
        else:
            where_clauses.append(f"benchmark_run_id IS NULL")
        if task_id:
            where_clauses.append(f"task_id = '{task_id}'")
        else:
            where_clauses.append(f"task_id IS NULL")
        if trace_ids:
            where_clauses.append(f"trace_ids @> '\"{trace_ids}\"'::jsonb")
        else:
            where_clauses.append(f"trace_ids IS NULL")

        if created_after:
            where_clauses.append(f"created_at >= '{created_after.isoformat()}'")
        if created_before:
            where_clauses.append(f"created_at <= '{created_before.isoformat()}'")
        if updated_after:
            where_clauses.append(f"updated_at >= '{updated_after.isoformat()}'")
        if updated_before:
            where_clauses.append(f"updated_at <= '{updated_before.isoformat()}'")
        if filter:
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
            query += f" LIMIT {limit}"

        results = self.db.execute(query)

        return self._process_query_results(results)

    def get(self, benchmark_run_id: str = None, task_id: str = None, trace_ids: list[str] = None) -> Optional[ExecutionAnalysisResponse]:
        """Get a single execution analysis by natural keys.

        Args:
            benchmark_run_id: The benchmark run ID
            task_id: The task ID (optional, for benchmark executions)
            trace_ids: The trace IDs (optional, for user executions)

        Returns:
            ExecutionAnalysis model or None if not found

        Example:
            analysis = ocean.analyses.get("benchmark_123", task_id="Task_35")
            # or for user executions:
            analysis = ocean.analyses.get("benchmark_123", trace_ids=["trace_456"])
        """
        if not benchmark_run_id and not task_id and (not trace_ids or len(trace_ids) == 0):
            raise ValueError("Must specify either benchmark_run_id, task_id, or trace_ids")

        results = self.query(benchmark_run_id=benchmark_run_id, task_id=task_id, trace_ids=trace_ids, limit=1)

        return results[0] if results else None

    def get_all_by_benchmark_run(self, benchmark_run_id: str) -> List[ExecutionAnalysisResponse]:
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

        return self._process_query_results(results)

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

        return self._process_query_results(results)

    def get_all_by_traces(self, trace_ids: list[str]) -> List[ExecutionAnalysisResponse]:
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

        return self._process_query_results(results)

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

        if kwargs.get("benchmark_run_id"):
            where_clauses.append(f"benchmark_run_id = '{kwargs['benchmark_run_id']}'")
        if kwargs.get("task_id"):
            where_clauses.append(f"task_id = '{kwargs['task_id']}'")
        if kwargs.get("trace_ids"):
            where_clauses.append(f"trace_ids @> '\"{kwargs['trace_ids']}\"'::jsonb")
        if kwargs.get("created_after"):
            where_clauses.append(f"created_at >= '{kwargs['created_after'].isoformat()}'")
        if kwargs.get("created_before"):
            where_clauses.append(f"created_at <= '{kwargs['created_before'].isoformat()}'")
        if kwargs.get("updated_after"):
            where_clauses.append(f"updated_at >= '{kwargs['updated_after'].isoformat()}'")
        if kwargs.get("updated_before"):
            where_clauses.append(f"updated_at <= '{kwargs['updated_before'].isoformat()}'")
        if kwargs.get("filter"):
            where_clauses.append(kwargs["filter"])

        query = "SELECT COUNT(*) as count FROM execution_analysis"

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        result = self.db.execute(query)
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

        return self.query(
            created_after=start_date,
            limit=limit
        )
