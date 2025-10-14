"""Model converter functions for database to Pydantic model conversion.

This module provides functions for converting raw database query results
into properly typed Pydantic model instances.
"""

from typing import Any, Dict, List, Optional, Union

from fundamental_ocean.models import (
    AgentTrace,
    BenchmarkExecutionResponse,
    UserExecutionResponse,
    VerificationResultResponse,
)


def to_response_models(
    results: List[Dict[str, Any]], db, analyses_queries
) -> List[Union[BenchmarkExecutionResponse, UserExecutionResponse]]:
    """Convert raw database results to model instances.

    Args:
        results: List of raw database results
        db: Database instance
        analyses_queries: ExecutionAnalysisQueries instance

    Returns:
        List of BenchmarkExecutionResponse or UserExecutionResponse models
    """
    model_instances = []

    for result in results:
        # Convert agent_trace if present
        agent_trace = convert_agent_trace(result.get("agent_trace"))

        # Convert verifications if present
        verifications = convert_verifications(result.get("verifications", []))

        # Prepare base execution data
        execution_data = prepare_execution_data(result)
        execution_data["agent_trace"] = agent_trace

        # Fetch execution analyses for this execution
        execution_analyses = fetch_execution_analyses(result, analyses_queries)

        # Create appropriate model based on source
        if result.get("source") == "benchmark":
            model = create_benchmark_execution_response(
                execution_data, result, verifications, execution_analyses
            )
        else:  # source == "user"
            model = create_user_execution_response(
                execution_data, result, execution_analyses
            )

        model_instances.append(model)

    return model_instances


def convert_agent_trace(
    agent_trace_data: Optional[Dict[str, Any]],
) -> Optional[AgentTrace]:
    """Convert agent_trace data to AgentTrace model.

    Args:
        agent_trace_data: Raw agent trace data from database

    Returns:
        AgentTrace model or None if no data
    """
    if not agent_trace_data or not agent_trace_data.get("id"):
        # LEFT JOIN returns JSON object with NULL fields
        # Only validate if we have real data (id is not NULL)
        return None

    return AgentTrace.model_validate(agent_trace_data)


def convert_verifications(
    verifications_data: List[Dict[str, Any]],
) -> List[VerificationResultResponse]:
    """Convert verification data to VerificationResultResponse models.

    Args:
        verifications_data: List of raw verification data

    Returns:
        List of VerificationResultResponse models
    """
    verifications = []
    for v in verifications_data:
        # Handle nested verifier agent trace
        if v.get("verifier_agent_trace"):
            v["verifier_trace"] = AgentTrace.model_validate(
                v.pop("verifier_agent_trace")
            )
        # Map database column names to model field names
        if "verification_type" in v:
            v["type"] = v.pop("verification_type")
        if "verification_metadata" in v:
            v["metadata"] = v.pop("verification_metadata")
        if "verification_started_at" in v:
            v["started_at"] = v.pop("verification_started_at")
        if "verification_ended_at" in v:
            v["ended_at"] = v.pop("verification_ended_at")
        if "verification_duration_ms" in v:
            v["duration_ms"] = v.pop("verification_duration_ms")

        # Convert datetime objects to ISO format strings for Pydantic models
        for datetime_field in ["started_at", "ended_at"]:
            if (
                datetime_field in v
                and v[datetime_field]
                and hasattr(v[datetime_field], "isoformat")
            ):
                v[datetime_field] = v[datetime_field].isoformat()

        verifications.append(VerificationResultResponse.model_validate(v))

    return verifications


def prepare_execution_data(result: Dict[str, Any]) -> Dict[str, Any]:
    """Prepare base execution data with datetime conversions.

    Args:
        result: Raw database result

    Returns:
        Dict with execution data ready for model creation
    """
    # Convert datetime objects to ISO format strings for Pydantic models
    started_at = result.get("started_at")
    if started_at and hasattr(started_at, "isoformat"):
        started_at = started_at.isoformat()

    ended_at = result.get("ended_at")
    if ended_at and hasattr(ended_at, "isoformat"):
        ended_at = ended_at.isoformat()

    return {
        "id": result.get("id"),
        "output_files": result.get("output_files"),
        "code_execution_environment": result.get("code_execution_environment"),
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_ms": result.get("duration_ms"),
        "metadata": result.get("metadata"),
        "execution_context": result.get("execution_context"),
    }


def fetch_execution_analyses(result: Dict[str, Any], analyses_queries) -> List[Any]:
    """Fetch execution analyses for the execution.

    Args:
        result: Raw database result
        analyses_queries: ExecutionAnalysisQueries instance

    Returns:
        List of ExecutionAnalysis models
    """
    if result.get("source") == "benchmark":
        # For benchmark executions, get analyses by benchmark_run_id and task_id
        return analyses_queries.query(
            benchmark_run_id=result.get("benchmark_run_id"),
            task_id=result.get("task_id"),
        )
    else:  # source == "user"
        # For user executions, get analyses by trace_id
        if result.get("agent_trace") and result["agent_trace"].get("trace_id"):
            return analyses_queries.get_by_trace(
                trace_id=result["agent_trace"]["trace_id"],
            )
    return []


def create_benchmark_execution_response(
    execution_data: Dict[str, Any],
    result: Dict[str, Any],
    verifications: List[VerificationResultResponse],
    execution_analyses: List[Any],
) -> BenchmarkExecutionResponse:
    """Create BenchmarkExecutionResponse model.

    Args:
        execution_data: Base execution data
        result: Raw database result
        verifications: List of verification models
        execution_analyses: List of execution analysis models

    Returns:
        BenchmarkExecutionResponse model
    """
    benchmark_data = {
        **execution_data,
        "id": result.get("id"),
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
    return BenchmarkExecutionResponse(**benchmark_data)


def create_user_execution_response(
    execution_data: Dict[str, Any],
    result: Dict[str, Any],
    execution_analyses: List[Any],
) -> UserExecutionResponse:
    """Create UserExecutionResponse model.

    Args:
        execution_data: Base execution data
        result: Raw database result
        execution_analyses: List of execution analysis models

    Returns:
        UserExecutionResponse model
    """
    return UserExecutionResponse(
        **execution_data,
        initial_files=result.get("initial_files", []),
        execution_analyses=execution_analyses[0]
        if execution_analyses and len(execution_analyses) > 0
        else None,
    )
