"""Model converter functions for database to Pydantic model conversion.

This module provides functions for converting raw database query results
into properly typed Pydantic model instances.
"""

from typing import Any, Dict, List, Optional, Union

from fundamental_ocean.models import (
    AgentTrace,
    BenchmarkExecutionResponse,
    ExecutionAnalysisResponse,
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

    for execution_data in results:
        # Convert agent_traces array if present
        agent_traces = convert_agent_traces(execution_data.get("agent_traces", []))

        # Convert verifications if present
        verifications = convert_verifications(execution_data.get("verifications", []))

        # Prepare base execution data
        execution_data["agent_traces"] = agent_traces

        # Fetch execution analyses for this execution
        execution_analyses = fetch_execution_analyses(execution_data, analyses_queries)

        # Create appropriate model based on source
        if execution_data.get("source") == "benchmark":
            model = create_benchmark_execution_response(
                execution_data, verifications, execution_analyses
            )
        else:  # source == "user"
            model = create_user_execution_response(execution_data, execution_analyses)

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


def convert_agent_traces(
    agent_traces_data: Union[List[Dict[str, Any]], Any],
) -> List[AgentTrace]:
    """Convert agent_traces array data to list of AgentTrace models.

    Args:
        agent_traces_data: Raw agent traces data from database (JSONB array)

    Returns:
        List of AgentTrace models
    """
    if not agent_traces_data:
        return []

    # Handle case where data is already a list
    if not isinstance(agent_traces_data, list):
        return []

    traces = []
    for trace_data in agent_traces_data:
        if trace_data and trace_data.get("id"):
            traces.append(AgentTrace.model_validate(trace_data))

    return traces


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

        verifications.append(VerificationResultResponse.model_validate(v))

    return verifications


def convert_execution_analyses(
    results: List[Dict[str, Any]],
) -> List[ExecutionAnalysisResponse]:
    """Convert execution analysis data to ExecutionAnalysisResponse models.

    Args:
        results: List of raw execution analysis data from database

    Returns:
        List of ExecutionAnalysisResponse models
    """
    return [ExecutionAnalysisResponse.model_validate(result) for result in results]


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
        # For user executions, get analyses by trace_id from first agent trace
        agent_traces = result.get("agent_traces", [])
        if agent_traces and len(agent_traces) > 0 and agent_traces[0].get("trace_id"):
            return analyses_queries.get_by_trace(
                trace_id=agent_traces[0]["trace_id"],
            )
    return []


def create_benchmark_execution_response(
    execution_data: Dict[str, Any],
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
        "id": execution_data.get("execution_id") or execution_data.get("id"),
        "benchmark_run_id": execution_data.get("benchmark_run_id", ""),
        "task_id": execution_data.get("task_id", ""),
        "verification_ids": execution_data.get("verification_ids"),
        "verifications": verifications,
        "avg_verification_score": execution_data.get("avg_verification_score"),
        "verification_count": execution_data.get("verification_count"),
        "min_verification_score": execution_data.get("min_verification_score"),
        "max_verification_score": execution_data.get("max_verification_score"),
        "execution_analyses": execution_analyses if execution_analyses else None,
    }
    return BenchmarkExecutionResponse(**benchmark_data)


def create_user_execution_response(
    execution_data: Dict[str, Any],
    execution_analyses: List[Any],
) -> UserExecutionResponse:
    """Create UserExecutionResponse model.

    Args:
        execution_data: Base execution data
        execution_analyses: List of execution analysis models

    Returns:
        UserExecutionResponse model
    """
    user_data = {
        **execution_data,
        "id": execution_data.get("execution_id") or execution_data.get("id"),
        "initial_files": execution_data.get("initial_files", []),
        "execution_analyses": execution_analyses[0]
        if execution_analyses and len(execution_analyses) > 0
        else None,
    }
    return UserExecutionResponse(**user_data)
