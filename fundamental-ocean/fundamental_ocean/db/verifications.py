"""Verification queries (Layer 2) - Domain-specific query interface."""

from typing import Any, Dict, List, Optional

from fundamental_ocean.db.database import Database
from fundamental_ocean.models import VerificationResultResponse


class VerificationQueries:
    """Query interface for verification results.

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
        verification_id: Optional[str] = None,
        trace_id: Optional[str] = None,
        task_id: Optional[str] = None,
        benchmark_run_id: Optional[str] = None,
        min_score: Optional[float] = None,
        max_score: Optional[float] = None,
        verification_type: Optional[str] = None,
        filter: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[VerificationResultResponse]:
        """Query verification results.

        Args:
            verification_id: Filter by verification ID
            trace_id: Filter by associated trace ID
            task_id: Filter by associated task ID
            benchmark_run_id: Filter by benchmark run ID
            min_score: Minimum verification score
            max_score: Maximum verification score
            verification_type: Filter by verification type
            filter: Raw SQL WHERE clause (escape hatch)
            limit: Maximum number of results

        Returns:
            List of VerificationResultResponse models

        Example:
            # Get high-scoring verifications
            verifications = ocean.verifications.query(
                benchmark_run_id="abc123",
                min_score=9.0
            )

            # Get verifications for specific trace
            verifications = ocean.verifications.query(
                trace_id="trace_12345"
            )
        """
        where_clauses = []

        if verification_id:
            where_clauses.append(f"vr.verification_id = '{verification_id}'")
        if trace_id:
            where_clauses.append(f"vr.trace_id = '{trace_id}'")
        if task_id:
            where_clauses.append(f"vr.task_id = '{task_id}'")
        if benchmark_run_id:
            where_clauses.append(f"vr.benchmark_run_id = '{benchmark_run_id}'")
        if min_score is not None:
            where_clauses.append(f"vr.score >= {min_score}")
        if max_score is not None:
            where_clauses.append(f"vr.score <= {max_score}")
        if verification_type:
            where_clauses.append(f"vr.type = '{verification_type}'")
        if filter:
            where_clauses.append(filter)

        # Build query
        query = """
        SELECT
            vr.verification_id,
            vr.trace_id,
            vr.task_id,
            vr.benchmark_run_id,
            vr.type as verification_type,
            vr.score,
            vr.reason,
            vr.started_at as verification_started_at,
            vr.ended_at as verification_ended_at,
            vr.duration_ms as verification_duration_ms,
            t.code_execution_environment,
            (SELECT at_inner.agent_name FROM agent_traces at_inner WHERE at_inner.id = ANY(t.agent_trace_ids) LIMIT 1) as agent_name,
            (SELECT at_inner.model FROM agent_traces at_inner WHERE at_inner.id = ANY(t.agent_trace_ids) LIMIT 1) as model
        FROM verification_results vr
        JOIN executions t ON vr.trace_id = t.id
        """

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        query += " ORDER BY vr.score DESC, vr.started_at DESC"

        if limit:
            query += f" LIMIT {limit}"

        results = self.db.execute(query)
        return self._convert_to_models(results)

    def get(self, verification_id: str) -> Optional[VerificationResultResponse]:
        """Get a single verification by ID.

        Args:
            verification_id: The verification ID to retrieve

        Returns:
            VerificationResultResponse model or None if not found
        """
        results = self.query(verification_id=verification_id, limit=1)
        return results[0] if results else None

    def _convert_to_models(
        self, results: List[Dict[str, Any]]
    ) -> List[VerificationResultResponse]:
        """Convert raw database results to VerificationResult model instances.

        Args:
            results: List of raw database results

        Returns:
            List of VerificationResultResponse model instances
        """
        # Simple field name mapping for database columns that don't match model fields
        for result in results:
            if "verification_type" in result:
                result["type"] = result.pop("verification_type")
            if "verification_started_at" in result:
                result["started_at"] = result.pop("verification_started_at")
            if "verification_ended_at" in result:
                result["ended_at"] = result.pop("verification_ended_at")
            if "verification_duration_ms" in result:
                result["duration_ms"] = result.pop("verification_duration_ms")
            if "verification_metadata" in result:
                result["metadata"] = result.pop("verification_metadata")

        # Pydantic handles the rest, including validation and type conversion
        return [VerificationResultResponse.model_validate(result) for result in results]

    def count(self, **kwargs) -> int:
        """Count verifications matching filters.

        Args:
            **kwargs: Same parameters as query()

        Returns:
            Integer count
        """
        where_clauses = []

        if kwargs.get("verification_id"):
            where_clauses.append(f"vr.verification_id = '{kwargs['verification_id']}'")
        if kwargs.get("trace_id"):
            where_clauses.append(f"vr.trace_id = '{kwargs['trace_id']}'")
        if kwargs.get("task_id"):
            where_clauses.append(f"vr.task_id = '{kwargs['task_id']}'")
        if kwargs.get("benchmark_run_id"):
            where_clauses.append(
                f"vr.benchmark_run_id = '{kwargs['benchmark_run_id']}'"
            )
        if kwargs.get("min_score") is not None:
            where_clauses.append(f"vr.score >= {kwargs['min_score']}")
        if kwargs.get("max_score") is not None:
            where_clauses.append(f"vr.score <= {kwargs['max_score']}")
        if kwargs.get("verification_type"):
            where_clauses.append(f"vr.type = '{kwargs['verification_type']}'")
        if kwargs.get("filter"):
            where_clauses.append(kwargs["filter"])

        query = """
        SELECT COUNT(*) as count
        FROM verification_results vr
        JOIN executions t ON vr.trace_id = t.id
        """

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        result = self.db.execute(query)
        return result[0]["count"] if result else 0
