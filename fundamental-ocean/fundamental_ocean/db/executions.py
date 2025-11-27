"""Execution queries (Layer 2) - Domain-specific query interface."""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from fundamental_ocean.db.analyses import ExecutionAnalysisQueries
from fundamental_ocean.db.database import Database
from fundamental_ocean.db.helpers import (
    agent_trace_operations,
    filter_builder,
    model_converter,
    query_builder,
    verification_operations,
)
from fundamental_ocean.models import (
    BenchmarkExecution,
    BenchmarkExecutionResponse,
    ExecutionStatus,
    UserExecution,
    UserExecutionResponse,
    VerificationResult,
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
    trace_id: str  # Ocean trace ID
    agent_trace_ids: Optional[List[str]]  # Database-generated agent trace UUIDs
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
        include_fields: Optional[List[str]] = None,
    ) -> List[Union[BenchmarkExecutionResponse, UserExecutionResponse]]:
        """Query executions with common filters and execution analyses.

        WARNING: This method has known performance issues with large datasets (20k+ rows).
        The issue is caused by:
        1. GROUP BY on 20+ columns (see _build_query lines 245-248)
        2. ORDER BY avg_verification_score which requires computing aggregates for ALL rows
        3. Heavy JSON data including full agent traces with message history

        For summary statistics, use list_benchmark_runs() instead which is optimized for aggregations.

        TODO: Consider creating a list_executions() method that returns individual records
        without GROUP BY for use cases that need detailed data but not aggregations.

        Args:
            benchmark_run_id: Filter by benchmark run ID (from executions table)
            task_id: Filter by task ID (from executions table)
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
            include_fields: List of specific fields to include. If None, selects all fields.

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

            # Query only specific fields (optimized)
            executions = ocean.executions.query(
                benchmark_run_id="abc123",
                include_fields=["execution_id", "task_id", "benchmark_run_id", "avg_verification_score"],
                limit=10
            )
        """
        # Build WHERE and HAVING clauses using filter builder
        where_clauses, having_clauses, filter_params = filter_builder.build_filters(
            benchmark_run_id=benchmark_run_id,
            task_id=task_id,
            agent_name=agent_name,
            model=model,
            code_execution_environment=code_execution_environment,
            min_score=min_score,
            max_score=max_score,
            min_duration_ms=min_duration_ms,
            max_duration_ms=max_duration_ms,
            started_after=started_after,
            started_before=started_before,
            source=source,
            trace_type=trace_type,
            filter=filter,
        )
        # Build the query using query builder
        query, query_params = query_builder.build_select_query(
            where_clauses, having_clauses, limit, include_fields
        )

        # Combine filter params and query params
        all_params = filter_params + query_params

        # Execute main query
        results = self.db.execute(query, tuple(all_params) if all_params else ())

        # Fetch full verification details for each execution using verification_ids
        for result in results:
            if result.get("verification_ids"):
                # Fetch only the verifications listed in verification_ids
                verifications = verification_operations.fetch_verifications(
                    self.db, result["execution_id"]
                )
                result["verifications"] = verifications if verifications else []
            else:
                result["verifications"] = []

        # Convert results to model instances
        return model_converter.to_response_models(results, self.db, self.analyses)

    def get(
        self, execution_id: Optional[str] = None, trace_id: Optional[str] = None
    ) -> Optional[Union[BenchmarkExecutionResponse, UserExecutionResponse]]:
        """Get a single execution by execution ID or trace ID with execution analyses.

        Args:
            execution_id: The execution ID (database UUID from executions table) to retrieve
            trace_id: Alternative parameter name for execution_id (for backwards compatibility)

        Returns:
            Execution dictionary with execution analyses or None if not found

        Example:
            execution = ocean.executions.get(execution_id="abc-123-uuid")
            if execution:
                print(f"Score: {execution['avg_verification_score']}")
                if execution.execution_analyses:
                    print(f"Found {len(execution.execution_analyses)} analyses")
        """
        if not execution_id and not trace_id:
            raise ValueError("Must specify either execution_id or trace_id")

        # Build parameterized query directly instead of using filter escape hatch
        id_value = trace_id if trace_id else execution_id

        where_clauses = [
            "(t.benchmark_run_id IS NOT NULL AND t.benchmark_run_id != '')",
            "t.id = %s",
        ]
        params = [id_value]

        # Build query using query_builder pattern
        query = (
            """
            SELECT
                t.id as trace_id,
                t.id as execution_id,
                t.trace_type,
                t.task_id,
                t.benchmark_run_id,
                t.agent_trace_ids,
                t.code_execution_environment,
                t.output_files,
                t.metadata,
                t.execution_context,
                t.started_at,
                t.ended_at,
                t.duration_ms,
                t.status,
                t.status_reason,
                t.source,
                t.verification_ids,
                COALESCE(
                    (
                        SELECT jsonb_agg(
                            jsonb_build_object(
                                'id', at_inner.id,
                                'agent_trace_id', at_inner.id,
                                'agent_name', at_inner.agent_name,
                                'trace_id', at_inner.trace_id,
                                'message_history', at_inner.message_history,
                                'tools', at_inner.tools,
                                'model', at_inner.model,
                                'langgraph_trace', at_inner.langgraph_trace,
                                'created_at', at_inner.created_at
                            )
                        )
                        FROM agent_traces at_inner
                        WHERE at_inner.id = ANY(t.agent_trace_ids)
                    ),
                    '[]'::jsonb
                ) as agent_traces,
                ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
                COUNT(vr.verification_id) as verification_count,
                ROUND(MIN(vr.score)::numeric, 2) as min_verification_score,
                ROUND(MAX(vr.score)::numeric, 2) as max_verification_score
            FROM executions t
            LEFT JOIN verification_results vr ON t.id = vr.trace_id
                AND vr.score >= 0 AND vr.score <= 10
            WHERE """
            + " AND ".join(where_clauses)
            + """
            GROUP BY t.id, t.trace_type, t.task_id, t.benchmark_run_id, t.agent_trace_ids,
                     t.code_execution_environment, t.output_files, t.metadata, t.execution_context,
                     t.started_at, t.ended_at, t.duration_ms, t.source, t.verification_ids
            LIMIT 1
        """
        )

        execution_results = self.db.execute(query, tuple(params))

        if not execution_results:
            return None

        # Fetch full verification details for the execution
        for result in execution_results:
            if result.get("verification_ids"):
                # Fetch only the verifications listed in verification_ids
                verifications = verification_operations.fetch_verifications(
                    self.db, result["execution_id"]
                )
                result["verifications"] = verifications if verifications else []
            else:
                result["verifications"] = []

        # Convert to response model using existing helper
        from fundamental_ocean.db.helpers.model_converter import to_response_models

        results = to_response_models(
            execution_results, self.db, analyses_queries=self.analyses
        )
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
        # Extract limit before passing to build_filters (it's not a filter parameter)
        kwargs_copy = kwargs.copy()
        kwargs_copy.pop("limit", None)  # Remove limit if present

        # Build WHERE and HAVING clauses using filter builder
        where_clauses, having_clauses, filter_params = filter_builder.build_filters(
            **kwargs_copy
        )

        # Build COUNT query using query builder
        query = query_builder.build_count_query(where_clauses, having_clauses)

        result = self.db.execute(query, tuple(filter_params) if filter_params else ())
        return result[0]["count"] if result else 0

    def create(
        self,
        execution: Union[BenchmarkExecution, UserExecution],
        verifications: Optional[List[VerificationResult]] = None,
    ) -> CreatedExecution:
        """Create a new execution with optional verifications.

        Args:
            execution: BenchmarkExecution or UserExecution model instance (agent_traces is optional)
            verifications: Optional list of VerificationResult model instances to create atomically

        Returns:
            CreatedExecution with database-generated ID and key fields

        Example:
            # Create execution without agent_traces or verifications
            execution = BenchmarkExecution(
                benchmark_run_id="benchmark_20250101_120000_abc12345",
                task_id="Task_1"
            )
            result = ocean.executions.create(execution)

            # Create execution with agent_traces
            execution = BenchmarkExecution(
                benchmark_run_id="benchmark_20250101_120000_abc12345",
                task_id="Task_1",
                agent_traces=[
                    AgentTrace(
                        agent_name="longcut",
                        trace_id="trace_123",
                        message_history=[],
                        model="gpt-4"
                    )
                ]
            )
            result = ocean.executions.create(execution)

            # Create execution with verifications atomically
            verifications = [
                VerificationResult(
                    verification_id="v0",
                    task_id="Task_1",
                    benchmark_run_id="benchmark_20250101_120000_abc12345",
                    trace_id="",  # Will be auto-populated
                    type="agent",
                    score=9.5,
                    reason="Correct implementation"
                )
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
            trace_type = "user"  # Manual user interaction
            source = "user"

        # Extract agent_traces (will be inserted by helper function if provided)
        agent_traces = execution.agent_traces if execution.agent_traces else []

        # Prepare data for insertion by converting the execution model to a dictionary
        # exclude_unset=True means only fields that were explicitly set are included
        # mode='json' triggers field serializers (e.g., ExecutionStatus enum -> string)
        data = execution.model_dump(exclude_unset=True, mode="json")

        # Remove agent_traces from data since they will be inserted separately
        data.pop("agent_traces", None)

        data["trace_type"] = trace_type  # Add required database fields
        data["source"] = source

        # Handle optional fields - set defaults and convert dicts to JSON
        # These fields are optional in the database schema but required for the INSERT query
        for field in [
            "benchmark_run_id",
            "task_id",
            "code_execution_environment",
            "initial_files",
            "output_files",
            "metadata",
            "execution_context",
            "started_at",
            "ended_at",
            "duration_ms",
            "status",
            "status_reason",
        ]:
            if field not in data:
                # Field is missing from the execution model - set to NULL for database
                # This prevents KeyError when building the INSERT query
                data[field] = None
            elif field in ["metadata", "execution_context"] and isinstance(
                data[field], dict
            ):
                # These fields are JSONB columns in PostgreSQL and require JSON strings, not Python dicts
                # Convert Python dict to JSON string for database compatibility
                # Use default=str to handle datetime and other non-JSON-serializable objects
                data[field] = json.dumps(data[field], default=str)

        # Status enum is automatically serialized by @field_serializer in model class

        # Always use a transaction for consistency
        with self.db.transaction():
            # Insert agent_traces if provided and get their IDs
            agent_trace_ids = []
            trace_id = None
            if agent_traces:
                for trace in agent_traces:
                    trace_id_single, trace_id_str = (
                        agent_trace_operations.insert_agent_trace(self.db, trace)
                    )
                    agent_trace_ids.append(trace_id_single)
                    # Keep the first trace_id for backwards compatibility
                    if trace_id is None:
                        trace_id = trace_id_str
                data["agent_trace_ids"] = agent_trace_ids
            else:
                data["agent_trace_ids"] = None

            # Insert execution into executions table
            query = """
                INSERT INTO executions (
                    trace_type, source, benchmark_run_id, task_id,
                    agent_trace_ids, code_execution_environment, initial_files, output_files, metadata, execution_context,
                    started_at, ended_at, duration_ms, status, status_reason
                )
                VALUES (
                    %(trace_type)s, %(source)s, %(benchmark_run_id)s, %(task_id)s,
                    %(agent_trace_ids)s::UUID[], %(code_execution_environment)s, %(initial_files)s, %(output_files)s, %(metadata)s, %(execution_context)s,
                    %(started_at)s, %(ended_at)s, %(duration_ms)s, %(status)s, %(status_reason)s
                )
                RETURNING *
            """

            result = self.db.execute(query, data)
            if not result or len(result) == 0:
                raise Exception("Failed to create execution")

            created_execution = CreatedExecution(
                id=result[0]["id"],
                trace_id=trace_id,
                agent_trace_ids=agent_trace_ids if agent_trace_ids else None,
                benchmark_run_id=getattr(execution, "benchmark_run_id", None),
                task_id=getattr(execution, "task_id", None),
            )

            # Insert verifications if provided
            if verifications:
                verification_ids = verification_operations.create_verifications(
                    self.db, created_execution.id, verifications, execution
                )

                # Update the executions.verification_ids field
                update_query = """
                    UPDATE executions
                    SET verification_ids = %(verification_ids)s
                    WHERE id = %(execution_id)s
                """
                self.db.execute(
                    update_query,
                    {
                        "verification_ids": verification_ids,
                        "execution_id": created_execution.id,
                    },
                )

            return created_execution

    def update(
        self,
        execution_id: str,
        *,
        code_execution_environment: Optional[str] = None,
        output_files: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        execution_context: Optional[Dict[str, Any]] = None,
        agent_trace_ids: Optional[
            List[str]
        ] = None,  # List of agent trace UUIDs to set (replaces array)
        agent_traces: Optional[
            List[Any]
        ] = None,  # List of AgentTrace instances (creates and replaces array)
        started_at: Optional[datetime] = None,
        ended_at: Optional[datetime] = None,
        duration_ms: Optional[int] = None,
        status: Optional[ExecutionStatus] = None,
        status_reason: Optional[str] = None,
        verifications: Optional[List[VerificationResult]] = None,
    ) -> Optional[Union[BenchmarkExecutionResponse, UserExecutionResponse]]:
        """Update an execution by execution ID with optional verifications update.

        Args:
            execution_id: The execution ID (database UUID from executions.id)
            code_execution_environment: Update execution environment (e.g., "excel", "spreadjs")
            output_files: Update output files list
            metadata: Update metadata (JSONB field)
            execution_context: Update execution context (JSONB field)
            agent_trace_ids: Replace the entire agent_trace_ids array with this list of UUIDs
            agent_traces: List of AgentTrace instances - creates new traces and replaces the array
            started_at: Update start timestamp
            ended_at: Update end timestamp
            duration_ms: Update duration in milliseconds
            status: Update execution status (ExecutionStatus enum)
            status_reason: Update status reason (human-readable explanation for failures)
            verifications: Optional list of VerificationResult model instances to replace existing verifications.
                          If provided, all existing verifications will be deleted and replaced
                          with the new ones atomically in a transaction.

        Returns:
            Updated execution model or None if not found

        Example:
            # Update execution environment and metadata
            updated = ocean.executions.update(
                "abc-123-uuid",
                code_execution_environment="excel",
                metadata={"version": "2.0", "notes": "Updated run"}
            )

            # Update timing information
            updated = ocean.executions.update(
                "abc-123-uuid",
                ended_at=datetime.now(),
                duration_ms=5000
            )

            # Update execution with new verifications (replaces all existing)
            updated = ocean.executions.update(
                "abc-123-uuid",
                verifications=[
                    VerificationResult(
                        verification_id="v0",
                        task_id="Task_1",
                        benchmark_run_id="benchmark_20250101_120000_abc12345",
                        trace_id="",  # Will be auto-populated
                        type="agent",
                        score=9.5,
                        reason="Updated verification"
                    )
                ]
            )

            # Update with new agent traces
            updated = ocean.executions.update(
                "abc-123-uuid",
                agent_traces=[
                    AgentTrace(
                        agent_name="shortcut",
                        trace_id="trace_456",
                        message_history=[],
                        model="gpt-4o"
                    ),
                    AgentTrace(
                        agent_name="verifier",
                        trace_id="trace_789",
                        message_history=[],
                        model="gpt-4o"
                    )
                ]
            )
        """
        # Build UPDATE query dynamically based on provided parameters
        update_fields = []
        params = {"execution_id": execution_id}

        # Handle agent traces updates
        new_agent_trace_ids_list = []

        # Option 1: agent_traces provided (list of AgentTrace instances) - creates and replaces entire array
        if agent_traces is not None:
            for trace in agent_traces:
                trace_id_single, _ = agent_trace_operations.insert_agent_trace(
                    self.db, trace
                )
                new_agent_trace_ids_list.append(trace_id_single)
            # Replace the entire array
            agent_trace_ids = new_agent_trace_ids_list

        # Check which fields were provided and add them to the update
        if code_execution_environment is not None:
            update_fields.append(
                "code_execution_environment = %(code_execution_environment)s"
            )
            params["code_execution_environment"] = code_execution_environment

        if output_files is not None:
            update_fields.append("output_files = %(output_files)s")
            params["output_files"] = output_files

        if metadata is not None:
            update_fields.append("metadata = %(metadata)s")
            # Convert dict to JSON string for JSONB column
            params["metadata"] = (
                json.dumps(metadata) if isinstance(metadata, dict) else metadata
            )

        if execution_context is not None:
            update_fields.append("execution_context = %(execution_context)s")
            # Convert dict to JSON string for JSONB column
            params["execution_context"] = (
                json.dumps(execution_context)
                if isinstance(execution_context, dict)
                else execution_context
            )

        # Handle agent_trace_ids update (replaces entire array)
        if agent_trace_ids is not None:
            update_fields.append("agent_trace_ids = %(agent_trace_ids)s::UUID[]")
            params["agent_trace_ids"] = agent_trace_ids

        if started_at is not None:
            update_fields.append("started_at = %(started_at)s")
            params["started_at"] = started_at

        if ended_at is not None:
            update_fields.append("ended_at = %(ended_at)s")
            params["ended_at"] = ended_at

        if duration_ms is not None:
            update_fields.append("duration_ms = %(duration_ms)s")
            params["duration_ms"] = duration_ms

        if status is not None:
            update_fields.append("status = %(status)s::execution_status_enum")
            # Convert ExecutionStatus enum to string value
            params["status"] = (
                status.value if isinstance(status, ExecutionStatus) else status
            )

        if status_reason is not None:
            update_fields.append("status_reason = %(status_reason)s")
            params["status_reason"] = status_reason

        # If no fields to update and no verifications, return None
        if not update_fields and verifications is None:
            return None

        # If verifications are provided or agent_traces were created, use a transaction for atomic operation
        if verifications is not None or new_agent_trace_ids_list:
            with self.db.transaction():
                # Update execution fields if any
                if update_fields:
                    query = f"""
                        UPDATE executions
                        SET {", ".join(update_fields)}
                        WHERE id = %(execution_id)s
                        RETURNING id, benchmark_run_id, task_id
                    """
                    result = self.db.execute(query, params)
                    if not result or len(result) == 0:
                        raise ValueError(
                            f"Execution with execution_id '{execution_id}' not found. You can't update an execution that doesn't exist."
                        )
                    execution_data = result[0]
                else:
                    # Just fetch the execution data for verifications
                    query = """
                        SELECT id, benchmark_run_id, task_id
                        FROM executions
                        WHERE id = %(execution_id)s
                    """
                    result = self.db.execute(query, params)
                    if not result or len(result) == 0:
                        raise ValueError(
                            f"Execution with execution_id '{execution_id}' not found. You can't update an execution that doesn't exist."
                        )
                    execution_data = result[0]

                # Replace verifications using verification operations
                verification_ids = verification_operations.replace_verifications(
                    self.db, execution_id, verifications, execution_data
                )

                # Update the executions.verification_ids field
                update_ids_query = """
                    UPDATE executions
                    SET verification_ids = %(verification_ids)s
                    WHERE id = %(execution_id)s
                """
                self.db.execute(
                    update_ids_query,
                    {
                        "verification_ids": verification_ids,
                        "execution_id": execution_id,
                    },
                )

                # Fetch and return the updated execution
                return self.get(execution_id)
        else:
            # No verifications - simple update without transaction
            query = f"""
                UPDATE executions
                SET {", ".join(update_fields)}
                WHERE id = %(execution_id)s
                RETURNING id
            """

            result = self.db.execute(query, params)

            # If update was successful, fetch and return the updated execution
            if result and len(result) > 0:
                return self.get(execution_id)

            # If we got here, the execution_id wasn't found
            raise ValueError(
                f"Execution with execution_id '{execution_id}' not found. You can't update an execution that doesn't exist."
            )

    def delete(self, id: str) -> bool:
        """Delete an execution by ID.

        Args:
            id: The execution trace ID to delete

        Returns:
            True if deletion was successful, False if ID not found

        Example:
            success = ocean.executions.delete("uuid-here")
        """
        query = "DELETE FROM executions WHERE id = %s RETURNING id"
        result = self.db.execute(query, (id,))
        return len(result) > 0

    def add_verifications(
        self,
        execution_id: str,
        verifications: List[VerificationResult],
    ) -> Optional[Union[BenchmarkExecutionResponse, UserExecutionResponse]]:
        """Add verifications to an existing execution without removing existing ones.
        Args:
            execution_id: The execution ID (database UUID FROM executions.id)
            verifications: List of VerificationResult model instances to append
        Returns:
            Updated execution model
        Raises:
            ValueError: If execution_id not found
        Example:
            # Add new verifications while keeping existing ones
            updated = ocean.executions.add_verifications(
                "abc-123-uuid",
                verifications=[
                    VerificationResult(
                        verification_id="v3",
                        task_id="Task_1",
                        benchmark_run_id="benchmark_20250101_120000_abc12345",
                        trace_id="",
                        type="human",
                        score=9.0,
                        reason="Additional verification"
                    )
                ]
            )
        """
        # Fetch execution data to verify it exists and get task_id/benchmark_run_id
        query = """
            SELECT id, benchmark_run_id, task_id
            FROM executions
            WHERE id = %(execution_id)s
        """
        result = self.db.execute(query, {"execution_id": execution_id})

        if not result or len(result) == 0:
            raise ValueError(f"Execution with execution_id '{execution_id}' not found")

        execution_data = result[0]

        # Append verifications using helper function
        new_verification_ids = verification_operations.append_verifications(
            self.db, execution_id, verifications, execution_data
        )

        # Update executions.verification_ids to append new IDs to existing ones
        update_query = """
            UPDATE executions
            SET verification_ids = COALESCE(verification_ids, ARRAY[]::text[]) || %(new_ids)s::text[]
            WHERE id = %(execution_id)s
        """
        self.db.execute(
            update_query,
            {"new_ids": new_verification_ids, "execution_id": execution_id},
        )

        # Fetch and return the updated execution
        return self.get(execution_id)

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

        # Build WHERE clauses with parameters
        where_clauses = [
            "t.trace_type = 'benchmark'",
            "t.created_at >= %s",
        ]
        params = [start_date]

        if benchmark_run_id:
            where_clauses.append("t.benchmark_run_id = %s")
            params.append(benchmark_run_id)

        if task_id:
            where_clauses.append("t.task_id = %s")
            params.append(task_id)

        # Build query using query builder
        query, query_params = query_builder.build_benchmark_runs_query(
            where_clauses, limit
        )

        # Combine filter params and query params
        all_params = params + query_params
        results = self.db.execute(query, tuple(all_params) if all_params else ())

        # Convert to list of dictionaries for easier consumption
        return results

    def get_batch_execution_summaries(
        self,
        benchmark_run_ids: List[str],
    ) -> Dict[str, Dict[str, int]]:
        """Get execution status counts for multiple benchmark runs in a single query.

        This is an optimized batch query for fetching execution summaries for multiple
        benchmark runs at once. It returns a dictionary mapping benchmark_run_id to
        a status count dictionary.

        This method is designed for the list endpoint where we need execution summaries
        for multiple runs but don't want to make N separate queries.

        Args:
            benchmark_run_ids: List of benchmark run IDs to fetch summaries for

        Returns:
            Dictionary mapping benchmark_run_id to execution summary dict.
            Example: {
                "run_123": {"completed": 50, "agent_running": 5, "verifying": 10},
                "run_456": {"completed": 100, "cancelled": 20}
            }

        Example:
            summaries = ocean.executions.get_batch_execution_summaries(
                ["benchmark_run_1", "benchmark_run_2", "benchmark_run_3"]
            )
            for run_id, summary in summaries.items():
                print(f"{run_id}: {summary.get('completed', 0)} completed")
        """
        if not benchmark_run_ids:
            return {}

        # Single aggregation query for all requested benchmark runs
        query = """
            SELECT benchmark_run_id, status, COUNT(*) as count
            FROM executions
            WHERE benchmark_run_id = ANY(%(run_ids)s)
              AND status IS NOT NULL
            GROUP BY benchmark_run_id, status
        """

        results = self.db.execute(query, {"run_ids": benchmark_run_ids})

        # Build the nested dictionary structure
        # Only include runs that have actual results - don't pre-populate with empty dicts
        # so callers can distinguish "no data" from "queried but empty"
        summaries: Dict[str, Dict[str, int]] = {}

        for row in results:
            run_id = row["benchmark_run_id"]
            status = row["status"]
            count = row["count"]
            if run_id not in summaries:
                summaries[run_id] = {}
            summaries[run_id][status] = count

        return summaries
