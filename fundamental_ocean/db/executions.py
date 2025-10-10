"""Execution queries (Layer 2) - Domain-specific query interface."""

from typing import List, Dict, Any, Optional, Union
from datetime import datetime
from dataclasses import dataclass
import json

from fundamental_ocean.db.database import Database
from fundamental_ocean.db.analyses import ExecutionAnalysisQueries
from fundamental_ocean.models import (
    BenchmarkExecutionResponse,
    UserExecutionResponse,
    AgentTrace,
    VerificationResultResponse,
    BenchmarkExecution,
    UserExecution,
)


@dataclass
class CreatedExecution:
    """Response from create() containing database-generated ID and key fields.

    This is returned instead of the original Pydantic model because:
    1. The database generates the ID which doesn't exist in the input model
    2. Pydantic models are immutable - we can't add the ID to them
    3. create_with_verifications() needs both the ID and original fields
    """
    id: str  # Database-generated UUID
    benchmark_run_id: Optional[str]  # From BenchmarkExecution
    task_id: Optional[str]  # From both execution types


class ExecutionQueries:
    """Query interface for execution traces.

    This is Layer 2 of the Ocean SDK - provides domain-specific queries
    with common filters as parameters.
    """

    def __init__(self, db: Database):
        """Initialize with database connection.

        Args:
            db: Database instance
        """
        self.db = db
        self.analyses = ExecutionAnalysisQueries(db)

    def query(
        self,
        *,
        benchmark_run_id: Optional[str] = None,
        task_id: Optional[str] = None,
        agent_name: Optional[str] = None,
        model: Optional[str] = None,
        code_execution_environment: Optional[str] = None,
        min_score: Optional[float] = None,
        max_score: Optional[float] = None,
        min_duration_ms: Optional[int] = None,
        max_duration_ms: Optional[int] = None,
        started_after: Optional[datetime] = None,
        started_before: Optional[datetime] = None,
        source: Optional[str] = None,
        trace_type: Optional[str] = None,
        filter: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[Union[BenchmarkExecutionResponse, UserExecutionResponse]]:
        """Query executions with common filters and execution analyses.

        Args:
            benchmark_run_id: Filter by benchmark run ID (from traces table)
            task_id: Filter by task ID (from traces table)
            agent_name: Filter by agent name from agent_traces (e.g., "shortcut", "longcut", "verifier")
            model: Filter by model name from agent_traces
            code_execution_environment: Filter by execution environment (e.g., "excel", "spreadjs")
            min_score: Minimum average verification score
            max_score: Maximum average verification score
            min_duration_ms: Minimum execution duration in milliseconds
            max_duration_ms: Maximum execution duration in milliseconds
            started_after: Filter executions started after this datetime
            started_before: Filter executions started before this datetime
            source: Filter by source (e.g., "user", "benchmark")
            trace_type: Filter by trace type ("user" or "benchmark")
            filter: Raw SQL WHERE/HAVING clause (escape hatch)
            limit: Maximum number of results

        Returns:
            List of BenchmarkExecutionResponse and UserExecutionResponse models with execution analyses

        Example:
            executions = ocean.executions.query(
                benchmark_run_id="abc123",
                min_score=8.0,
                environment="excel",
                limit=10
            )

            # Access execution analyses for each execution
            for execution in executions:
                if execution.execution_analyses:
                    print(f"Execution has {len(execution.execution_analyses)} analyses")
        """
        # Build WHERE clauses for non-aggregate conditions
        where_clauses = []

        if benchmark_run_id:
            where_clauses.append(f"t.benchmark_run_id = '{benchmark_run_id}'")
        if task_id:
            where_clauses.append(f"t.task_id = '{task_id}'")
        if agent_name:
            where_clauses.append(f"at.agent_name = '{agent_name}'")
        if model:
            where_clauses.append(f"at.model = '{model}'")
        if code_execution_environment:
            where_clauses.append(
                f"t.code_execution_environment = '{code_execution_environment}'"
            )
        if min_duration_ms:
            where_clauses.append(f"t.duration_ms >= {min_duration_ms}")
        if max_duration_ms:
            where_clauses.append(f"t.duration_ms <= {max_duration_ms}")
        if started_after:
            where_clauses.append(f"t.started_at >= '{started_after.isoformat()}'")
        if started_before:
            where_clauses.append(f"t.started_at <= '{started_before.isoformat()}'")
        if source:
            where_clauses.append(f"t.source = '{source}'")
        if trace_type:
            where_clauses.append(f"t.trace_type = '{trace_type}'")

        # Build HAVING clauses for aggregate conditions
        having_clauses = []

        if min_score is not None:
            having_clauses.append(f"AVG(vr.score) >= {min_score}")
        if max_score is not None:
            having_clauses.append(f"AVG(vr.score) <= {max_score}")

        # Add custom filter (can contain WHERE or HAVING conditions)
        if filter:
            # Simple heuristic: if it contains aggregates, add to HAVING, else WHERE
            if any(
                agg in filter.upper()
                for agg in ["AVG(", "COUNT(", "SUM(", "MIN(", "MAX("]
            ):
                having_clauses.append(filter)
            else:
                where_clauses.append(filter)

        # Build the query
        query = self._build_query(where_clauses, having_clauses, limit)

        # Execute main query
        results = self.db.execute(query)

        # Fetch full verification details for each execution
        for result in results:
            if result.get("verification_ids"):
                # Query for full verification details
                verifications_query = """
                SELECT
                    vr.verification_id,
                    vr.trace_id,
                    vr.task_id,
                    vr.benchmark_run_id,
                    vr.type as verification_type,
                    vr.score,
                    vr.reason,
                    vr.output_files,
                    vr.started_at as verification_started_at,
                    vr.ended_at as verification_ended_at,
                    vr.duration_ms as verification_duration_ms,
                    vr.metadata as verification_metadata,
                    -- Include verifier agent trace if exists
                    CASE
                        WHEN vr.verifier_trace_id IS NOT NULL THEN
                            jsonb_build_object(
                                'id', vat.id,
                                'agent_name', vat.agent_name,
                                'trace_id', vat.trace_id,
                                'message_history', vat.message_history,
                                'tools', vat.tools,
                                'model', vat.model,
                                'langgraph_trace', vat.langgraph_trace,
                                'created_at', vat.created_at
                            )
                        ELSE NULL
                    END as verifier_agent_trace
                FROM verification_results vr
                LEFT JOIN agent_traces vat ON vr.verifier_trace_id = vat.id
                WHERE vr.trace_id = %s
                ORDER BY vr.verification_id
                """

                verifications = self.db.execute(
                    verifications_query, (result["trace_id"],)
                )
                result["verifications"] = verifications
            else:
                result["verifications"] = []

        # Convert results to model instances
        return self._convert_to_models(results)

    def _build_query(
        self, where_clauses: List[str], having_clauses: List[str], limit: Optional[int]
    ) -> str:
        """Build the SQL query for executions.

        This query returns full data including agent traces and aggregated verification stats.
        Full verification details are fetched separately.
        """
        query = """
        SELECT
            t.id as trace_id,
            t.trace_type,
            t.task_id,
            t.benchmark_run_id,
            t.agent_trace_id,
            t.code_execution_environment,
            t.started_at,
            t.ended_at,
            t.duration_ms,
            t.source,
            t.verification_ids,
            -- Full agent trace content
            jsonb_build_object(
                'id', at.id,
                'agent_name', at.agent_name,
                'trace_id', at.trace_id,
                'message_history', at.message_history,
                'tools', at.tools,
                'model', at.model,
                'langgraph_trace', at.langgraph_trace,
                'created_at', at.created_at
            ) as agent_trace,
            -- Aggregate verification scores
            ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
            COUNT(vr.verification_id) as verification_count,
            ROUND(MIN(vr.score)::numeric, 2) as min_verification_score,
            ROUND(MAX(vr.score)::numeric, 2) as max_verification_score
        FROM traces t
        LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
        LEFT JOIN verification_results vr ON t.id = vr.trace_id
        """

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        query += """
        GROUP BY t.id, t.trace_type, t.task_id, t.benchmark_run_id, t.agent_trace_id,
                 t.code_execution_environment, t.started_at, t.ended_at, t.duration_ms,
                 t.source, t.verification_ids, at.id, at.agent_name, at.trace_id,
                 at.message_history, at.tools, at.model, at.langgraph_trace, at.created_at
        """

        if having_clauses:
            query += " HAVING " + " AND ".join(having_clauses)

        query += " ORDER BY avg_verification_score DESC NULLS LAST, t.started_at DESC"

        if limit:
            query += f" LIMIT {limit}"

        return query

    def get(self, trace_id: str) -> Optional[Union[BenchmarkExecutionResponse, UserExecutionResponse]]:
        """Get a single execution by trace ID with execution analyses.

        Args:
            trace_id: The trace ID (UUID) to retrieve

        Returns:
            Execution dictionary with execution analyses or None if not found

        Example:
            execution = ocean.executions.get("abc-123-uuid")
            if execution:
                print(f"Score: {execution['avg_verification_score']}")
                if execution.execution_analyses:
                    print(f"Found {len(execution.execution_analyses)} analyses")
        """
        results = self.query(filter=f"t.id = '{trace_id}'", limit=1)
        return results[0] if results else None

    def count(self, **kwargs) -> int:
        """Count executions matching filters.

        Args:
            **kwargs: Same parameters as query()

        Returns:
            Integer count

        Example:
            total = ocean.executions.count(
                benchmark_run_id="abc123",
                min_score=8.0
            )
        """
        # Build WHERE and HAVING clauses same as query()
        # But use COUNT query instead
        where_clauses = []
        having_clauses = []

        # Extract filter parameters (same logic as query())
        if kwargs.get("benchmark_run_id"):
            where_clauses.append(f"t.benchmark_run_id = '{kwargs['benchmark_run_id']}'")
        if kwargs.get("task_id"):
            where_clauses.append(f"t.task_id = '{kwargs['task_id']}'")
        if kwargs.get("agent_name"):
            where_clauses.append(f"at.agent_name = '{kwargs['agent_name']}'")
        if kwargs.get("code_execution_environment"):
            where_clauses.append(
                f"t.code_execution_environment = '{kwargs['code_execution_environment']}'"
            )

        if kwargs.get("min_score") is not None:
            having_clauses.append(f"AVG(vr.score) >= {kwargs['min_score']}")
        if kwargs.get("max_score") is not None:
            having_clauses.append(f"AVG(vr.score) <= {kwargs['max_score']}")

        if kwargs.get("filter"):
            filter_str = kwargs["filter"]
            if any(
                agg in filter_str.upper()
                for agg in ["AVG(", "COUNT(", "SUM(", "MIN(", "MAX("]
            ):
                having_clauses.append(filter_str)
            else:
                where_clauses.append(filter_str)

        # Build COUNT query
        query = """
        SELECT COUNT(*) as count
        FROM (
            SELECT t.id
            FROM traces t
            LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
            LEFT JOIN verification_results vr ON t.id = vr.trace_id
        """

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        query += " GROUP BY t.id"

        if having_clauses:
            query += " HAVING " + " AND ".join(having_clauses)

        query += ") as subquery"

        result = self.db.execute(query)
        return result[0]["count"] if result else 0

    def create(
        self,
        execution: Union[BenchmarkExecution, UserExecution],
        verifications: Optional[List[Dict[str, Any]]] = None
    ) -> CreatedExecution:
        """Create a new execution with optional verifications.

        Args:
            execution: BenchmarkExecution or UserExecution model instance
            verifications: Optional list of verification dicts to create atomically

        Returns:
            CreatedExecution with database-generated ID and key fields

        Example:
            # Create execution without verifications
            execution = BenchmarkExecution(
                benchmark_run_id="benchmark_20250101_120000_abc12345",
                task_id="Task_1"
            )
            result = ocean.executions.create(execution)

            # Create execution with verifications atomically
            verifications = [
                {
                    "verification_id": "v0",
                    "type": "agent",
                    "score": 9.5,
                    "reason": "Correct implementation"
                }
            ]
            result = ocean.executions.create(execution, verifications)
        """
        # Determine trace type based on model type
        # The database schema requires trace_type and source fields to distinguish between
        # benchmark executions (from automated testing) and user executions (from manual usage)
        if isinstance(execution, BenchmarkExecution):
            trace_type = "benchmark"  # Automated benchmark run
            source = "benchmark"
        else:
            trace_type = "user"       # Manual user interaction
            source = "user"

        # Prepare data for insertion by converting the execution model to a dictionary
        # exclude_unset=True means only fields that were explicitly set are included
        data = execution.model_dump(exclude_unset=True)
        data['trace_type'] = trace_type  # Add required database fields
        data['source'] = source

        # Handle optional fields - set defaults and convert dicts to JSON
        # These fields are optional in the database schema but required for the INSERT query
        for field in ['code_execution_environment', 'output_files', 'metadata', 'execution_context']:
            if field not in data:
                # Field is missing from the execution model - set to NULL for database
                # This prevents KeyError when building the INSERT query
                data[field] = None
            elif field in ['metadata', 'execution_context'] and isinstance(data[field], dict):
                # These fields are JSONB columns in PostgreSQL and require JSON strings, not Python dicts
                # Convert Python dict to JSON string for database compatibility
                data[field] = json.dumps(data[field])

        # Build INSERT query with all required and optional fields
        # The query uses parameterized placeholders (%(field_name)s) to prevent SQL injection
        # RETURNING * gives us back the inserted row with generated ID and timestamps
        query = """
            INSERT INTO traces (
                trace_type, source, benchmark_run_id, task_id,
                code_execution_environment, output_files, metadata, execution_context
            )
            VALUES (
                %(trace_type)s, %(source)s, %(benchmark_run_id)s, %(task_id)s,
                %(code_execution_environment)s, %(output_files)s, %(metadata)s, %(execution_context)s
            )
            RETURNING *
        """

        # If verifications are provided, use a transaction for atomic operation
        if verifications:
            with self.db.transaction():
                # Execute the INSERT query with the prepared data
                result = self.db.execute(query, data)
                if not result or len(result) == 0:
                    raise Exception("Failed to create execution")

                created_execution = CreatedExecution(
                    id=result[0]['id'],
                    benchmark_run_id=getattr(execution, 'benchmark_run_id', None),
                    task_id=getattr(execution, 'task_id', None)
                )

                # Create all verifications linked to this execution
                for verification in verifications:
                    # Prepare verification data (already a dict)
                    v_data = verification.copy() if isinstance(verification, dict) else verification.model_dump(exclude_unset=True)
                    v_data['trace_id'] = created_execution.id

                    # Ensure required fields are present
                    if 'task_id' not in v_data and hasattr(execution, 'task_id'):
                        v_data['task_id'] = execution.task_id
                    if 'benchmark_run_id' not in v_data and hasattr(execution, 'benchmark_run_id'):
                        v_data['benchmark_run_id'] = execution.benchmark_run_id

                    v_query = """
                        INSERT INTO verification_results (
                            verification_id, trace_id, task_id, benchmark_run_id,
                            type, score, reason, output_files, metadata
                        )
                        VALUES (
                            %(verification_id)s, %(trace_id)s, %(task_id)s, %(benchmark_run_id)s,
                            %(type)s, %(score)s, %(reason)s, %(output_files)s, %(metadata)s
                        )
                    """

                    # Handle optional fields with defaults
                    for field in ['output_files', 'metadata', 'reason']:
                        if field not in v_data:
                            v_data[field] = None

                    self.db.execute(v_query, v_data)

                return created_execution
        else:
            # No verifications - simple create without transaction
            result = self.db.execute(query, data)
            if result and len(result) > 0:
                # Return a proper response object with the database-generated ID
                return CreatedExecution(
                    id=result[0]['id'],
                    benchmark_run_id=getattr(execution, 'benchmark_run_id', None),
                    task_id=getattr(execution, 'task_id', None)
                )
            return None

    def delete(self, id: str) -> bool:
        """Delete an execution by ID.

        Args:
            id: The execution trace ID to delete

        Returns:
            True if deletion was successful, False if ID not found

        Example:
            success = ocean.executions.delete("uuid-here")
        """
        query = "DELETE FROM traces WHERE id = %s RETURNING id"
        result = self.db.execute(query, (id,))
        return len(result) > 0


    def _convert_to_models(
        self, results: List[Dict[str, Any]]
    ) -> List[Union[BenchmarkExecutionResponse, UserExecutionResponse]]:
        """Convert raw database results to model instances.

        Args:
            results: List of raw database results

        Returns:
            List of BenchmarkExecution or UserExecution model instances
        """
        model_instances = []

        for result in results:
            # Convert agent_trace if present and contains actual data
            # The LEFT JOIN with jsonb_build_object returns a JSON object even when no agent_trace exists,
            # but all fields will be NULL. We check if 'id' is not NULL to determine if there's real data.
            # Without this check, Pydantic validation fails because AgentTrace has required fields that
            # cannot be None (agent_name, trace_id, message_history, model).
            agent_trace = None
            if result.get("agent_trace") and result["agent_trace"].get("id"):
                # Only validate if we have a real agent_trace (id is not NULL)
                agent_trace = AgentTrace.model_validate(result["agent_trace"])

            # Convert verifications if present
            verifications = []
            if result.get("verifications"):
                for v in result["verifications"]:
                    # Handle nested verifier agent trace
                    if v.get("verifier_agent_trace"):
                        v["verifier_trace"] = AgentTrace.model_validate(
                            v.pop("verifier_agent_trace")
                        )
                    # Map verification_metadata to metadata
                    if "verification_metadata" in v:
                        v["metadata"] = v.pop("verification_metadata")
                    verifications.append(VerificationResultResponse.model_validate(v))


            # Prepare base execution data
            execution_data = {
                "agent_trace": agent_trace,
                "output_files": result.get("output_files"),
                "code_execution_environment": result.get("code_execution_environment"),
                "started_at": result.get("started_at"),
                "ended_at": result.get("ended_at"),
                "duration_ms": result.get("duration_ms"),
                "metadata": result.get("metadata"),
                "execution_context": result.get("execution_context"),
            }

            # Fetch execution analyses for this execution
            execution_analyses = []
            if result.get("source") == "benchmark":
                # For benchmark executions, get analyses by benchmark_run_id and task_id
                execution_analyses = self.analyses.query(
                    benchmark_run_id=result.get("benchmark_run_id"),
                    task_id=result.get("task_id")
                )
            else:  # source == "user"
                # For user executions, get analyses by trace_id
                if result.get("agent_trace") and result["agent_trace"].get("trace_id"):
                    execution_analyses = self.analyses.get_by_trace(
                        trace_id=result["agent_trace"]["trace_id"],
                    )

            # Create appropriate model based on source
            if result.get("source") == "benchmark":
                # Add verification statistics for benchmark executions
                benchmark_data = {
                    **execution_data,
                    "benchmark_run_id": result.get("benchmark_run_id", ""),
                    "task_id": result.get("task_id", ""),
                    "verification_ids": result.get("verification_ids"),
                    "verifications": verifications,
                    "avg_verification_score": result.get("avg_verification_score"),
                    "verification_count": result.get("verification_count"),
                    "min_verification_score": result.get("min_verification_score"),
                    "max_verification_score": result.get("max_verification_score"),
                    "execution_analyses": execution_analyses if execution_analyses else None,
                }
                model = BenchmarkExecutionResponse(**benchmark_data)
            else:  # source == "user"
                model = UserExecutionResponse(
                    **execution_data,
                    initial_files=result.get("initial_files", []),
                    execution_analyses=execution_analyses[0] if execution_analyses and len(execution_analyses) > 0 else None,
                )

            model_instances.append(model)

        return model_instances

    def list_benchmark_runs(
        self,
        *,
        hours: Optional[int] = 24,
        benchmark_run_id: Optional[str] = None,
        task_id: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """List benchmark runs with task count and verification score statistics.

        This method provides aggregated statistics for benchmark runs including
        the number of tasks and average verification scores.

        Args:
            hours: Number of hours to look back (default: 24)
            benchmark_run_id: Filter by benchmark run ID
            task_id: Filter by task ID
            limit: Maximum number of results

        Returns:
            List of benchmark run dictionaries with aggregated statistics

        Example:
            benchmarks = ocean.executions.list_benchmark_runs(hours=168, limit=50)  # Last week
        """
        from datetime import datetime, timedelta

        # Calculate the start date based on hours parameter
        start_date = datetime.now() - timedelta(hours=hours)

        # Build WHERE clauses
        where_clauses = [
            "t.trace_type = 'benchmark'",
            f"(t.created_at >= '{start_date.isoformat()}')"
        ]

        if benchmark_run_id:
            where_clauses.append(f"t.benchmark_run_id = '{benchmark_run_id}'")

        if task_id:
            where_clauses.append(f"t.task_id = '{task_id}'")

        # Build the query with verification joins and aggregations
        query = """
        SELECT
            t.benchmark_run_id,
            t.code_execution_environment,
            COUNT(DISTINCT t.task_id) as task_count,
            ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
            COUNT(vr.verification_id) as total_verifications,
            ROUND(MIN(vr.score)::numeric, 2) as min_score,
            ROUND(MAX(vr.score)::numeric, 2) as max_score,
            MIN(t.started_at) as earliest_start,
            MAX(t.ended_at) as latest_end
        FROM traces t
        LEFT JOIN verification_results vr ON t.id = vr.trace_id
        """

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        query += """
        GROUP BY t.benchmark_run_id, t.code_execution_environment
        ORDER BY t.benchmark_run_id DESC
        """

        if limit:
            query += f" LIMIT {limit}"

        # Execute the query
        results = self.db.execute(query)

        # Convert to list of dictionaries for easier consumption
        return results

