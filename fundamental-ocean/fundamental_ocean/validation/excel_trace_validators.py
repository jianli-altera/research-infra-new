#!/usr/bin/env python3
"""
Validates that all Excel executions have corresponding longcut agent traces with LangGraph data.

Validation Criteria:
1. Every trace with code_execution_environment == 'excel' must have an associated agent_trace
2. The agent_trace must have agent_name == 'longcut'
3. The agent_trace must have langgraph_trace != null

This ensures Excel executions are properly tracked with complete LangGraph trace data.

Usage:
    # Validate all Excel traces
    uv run python fundamental_ocean/validation/excel_trace_validators.py

    # Validate and delete invalid traces (with confirmation)
    uv run python fundamental_ocean/validation/excel_trace_validators.py --delete

    # Validate a specific trace
    uv run python fundamental_ocean/validation/excel_trace_validators.py --trace-id <trace_id>

    # Save results to JSON
    uv run python fundamental_ocean/validation/excel_trace_validators.py --output results.json
"""

import psycopg2
from typing import Dict, List, Any, Optional
from fundamental_ocean.config import get_database_url
from fundamental_ocean.validation.langgraph_validators import ValidationResult
from fundamental_ocean.validation.utils.trace_deletion import batch_delete_traces


def validate_excel_executions(
    connection_string: Optional[str] = None,
    fix_issues: bool = False,
    delete_invalid: bool = False,
) -> Dict[str, Any]:
    """
    Validate that all Excel executions have corresponding longcut traces with LangGraph data.

    Args:
        connection_string: Database connection string (uses default if not provided)
        fix_issues: If True, attempts to fix issues (currently not implemented)
        delete_invalid: If True, deletes invalid traces after confirmation

    Returns:
        Dictionary containing validation summary and details
    """
    conn_string = connection_string or get_database_url()
    conn = psycopg2.connect(conn_string)

    try:
        with conn.cursor() as cur:
            # Find all Excel executions
            cur.execute("""
                SELECT t.id, t.agent_trace_id, t.trace_type, t.source,
                       t.benchmark_run_id, t.task_id, t.created_at
                FROM traces t
                WHERE t.code_execution_environment = 'excel'
                ORDER BY t.created_at DESC
            """)
            excel_traces = cur.fetchall()

            print(f"🔍 Found {len(excel_traces)} Excel execution traces")

            # Check each Excel execution for proper agent trace
            invalid_traces = []
            traces_without_agent = []
            traces_with_wrong_agent = []
            traces_without_langgraph = []
            valid_traces = []

            for (
                trace_id,
                agent_trace_id,
                trace_type,
                source,
                benchmark_run_id,
                task_id,
                created_at,
            ) in excel_traces:
                if not agent_trace_id:
                    traces_without_agent.append(
                        {
                            "trace_id": trace_id,
                            "trace_type": trace_type,
                            "source": source,
                            "benchmark_run_id": benchmark_run_id,
                            "task_id": task_id,
                            "created_at": created_at,
                        }
                    )
                    invalid_traces.append(trace_id)
                    continue

                # Check the agent trace
                cur.execute(
                    """
                    SELECT agent_name, trace_id, langgraph_trace IS NOT NULL as has_langgraph
                    FROM agent_traces
                    WHERE id = %s
                """,
                    (agent_trace_id,),
                )

                agent_result = cur.fetchone()
                if not agent_result:
                    traces_without_agent.append(
                        {
                            "trace_id": trace_id,
                            "agent_trace_id": agent_trace_id,
                            "error": "Agent trace ID exists but record not found",
                        }
                    )
                    invalid_traces.append(trace_id)
                    continue

                agent_name, agent_trace_external_id, has_langgraph = agent_result

                if agent_name != "longcut":
                    traces_with_wrong_agent.append(
                        {
                            "trace_id": trace_id,
                            "agent_trace_id": agent_trace_id,
                            "agent_name": agent_name,
                            "expected": "longcut",
                        }
                    )
                    invalid_traces.append(trace_id)
                elif not has_langgraph:
                    traces_without_langgraph.append(
                        {
                            "trace_id": trace_id,
                            "agent_trace_id": agent_trace_id,
                            "agent_trace_external_id": agent_trace_external_id,
                        }
                    )
                    invalid_traces.append(trace_id)
                else:
                    valid_traces.append(trace_id)

            # Build summary
            summary = {
                "total_excel_traces": len(excel_traces),
                "valid_traces": len(valid_traces),
                "invalid_traces": len(invalid_traces),
                "invalid_trace_ids": invalid_traces,
                "issues": {
                    "no_agent_trace": {
                        "count": len(traces_without_agent),
                        "traces": traces_without_agent[:5],  # Show first 5
                    },
                    "wrong_agent_name": {
                        "count": len(traces_with_wrong_agent),
                        "traces": traces_with_wrong_agent[:5],
                    },
                    "no_langgraph_data": {
                        "count": len(traces_without_langgraph),
                        "traces": traces_without_langgraph[:5],
                    },
                },
            }

            # Handle deletion if requested
            if delete_invalid and invalid_traces:
                deleted_count, failed_traces = batch_delete_traces(
                    conn, invalid_traces, verbose=True
                )
                summary["deleted_traces"] = deleted_count

            return summary

    finally:
        conn.close()


def print_excel_validation_summary(summary: Dict[str, Any]):
    """Print a formatted validation summary for Excel executions."""
    print("\n" + "=" * 60)
    print("📋 EXCEL EXECUTION VALIDATION SUMMARY")
    print("=" * 60)

    print(f"📊 Total Excel traces: {summary['total_excel_traces']}")
    print(f"✅ Valid traces: {summary['valid_traces']}")
    print(f"❌ Invalid traces: {summary['invalid_traces']}")

    if "deleted_traces" in summary:
        print(f"🗑️  Deleted traces: {summary['deleted_traces']}")

    issues = summary["issues"]

    if issues["no_agent_trace"]["count"] > 0:
        print(f"\n🚨 Traces without agent_trace: {issues['no_agent_trace']['count']}")
        for trace in issues["no_agent_trace"]["traces"]:
            print(
                f"  - {trace['trace_id']} ({trace.get('trace_type', 'unknown')} - {trace.get('source', 'unknown')})"
            )

    if issues["wrong_agent_name"]["count"] > 0:
        print(f"\n🚨 Traces with wrong agent: {issues['wrong_agent_name']['count']}")
        for trace in issues["wrong_agent_name"]["traces"]:
            print(
                f"  - {trace['trace_id']}: has '{trace['agent_name']}', expected 'longcut'"
            )

    if issues["no_langgraph_data"]["count"] > 0:
        print(
            f"\n🚨 Traces without LangGraph data: {issues['no_langgraph_data']['count']}"
        )
        for trace in issues["no_langgraph_data"]["traces"]:
            print(
                f"  - {trace['trace_id']} (agent_trace: {trace['agent_trace_external_id']})"
            )

    print("=" * 60)


def validate_single_excel_trace(conn, trace_id: str) -> List[ValidationResult]:
    """Validate a single Excel execution trace."""

    validations = []

    with conn.cursor() as cur:
        # Get the trace details
        cur.execute(
            """
            SELECT t.id, t.agent_trace_id, t.code_execution_environment,
                   at.agent_name, at.trace_id as agent_trace_external_id,
                   at.langgraph_trace IS NOT NULL as has_langgraph
            FROM traces t
            LEFT JOIN agent_traces at ON at.id = t.agent_trace_id
            WHERE t.id = %s
        """,
            (trace_id,),
        )

        result = cur.fetchone()
        if not result:
            return [ValidationResult(False, f"Trace {trace_id} not found")]

        (
            trace_uuid,
            agent_trace_id,
            code_env,
            agent_name,
            agent_external_id,
            has_langgraph,
        ) = result

        # Check if it's an Excel execution
        if code_env != "excel":
            return [
                ValidationResult(
                    True, f"Trace is not an Excel execution (environment: {code_env})"
                )
            ]

        # Validate agent trace exists
        if not agent_trace_id:
            validations.append(
                ValidationResult(False, "Excel execution missing agent_trace_id")
            )
            return validations

        # Validate agent name
        if agent_name != "longcut":
            validations.append(
                ValidationResult(
                    False,
                    f"Wrong agent type: expected 'longcut', got '{agent_name}'",
                    {"agent_name": agent_name, "agent_trace_id": agent_external_id},
                )
            )
        else:
            validations.append(ValidationResult(True, "Correct agent type: longcut"))

        # Validate LangGraph data exists
        if not has_langgraph:
            validations.append(
                ValidationResult(
                    False,
                    "Missing langgraph_trace data",
                    {"agent_trace_id": agent_external_id},
                )
            )
        else:
            validations.append(ValidationResult(True, "Has langgraph_trace data"))

    return validations


def run_excel_validation_cron(delete_invalid: bool = True) -> Dict[str, Any]:
    """
    Modal cron job entry point for Excel trace validation.

    Args:
        delete_invalid: Whether to delete invalid traces (default: True for cron job)

    Returns:
        Validation summary dictionary
    """
    from datetime import datetime

    start_time = datetime.now()
    print(f"🚀 Starting Excel trace validation at {start_time}")

    try:
        # Run validation
        summary = validate_excel_executions(delete_invalid=delete_invalid)
        print_excel_validation_summary(summary)

        # Log high error rates
        if summary["total_excel_traces"] > 0:
            error_rate = (
                summary["invalid_traces"] / summary["total_excel_traces"]
            ) * 100
            if error_rate > 10:
                print(f"\n⚠️  WARNING: High Excel error rate: {error_rate:.1f}%")

        end_time = datetime.now()
        duration = end_time - start_time
        print(
            f"\n⏱️ Excel validation completed in {duration.total_seconds():.2f} seconds"
        )

        return summary

    except Exception as e:
        print(f"\n❌ Excel validation failed: {type(e).__name__}: {e}")
        raise


if __name__ == "__main__":
    # Run validation when script is executed directly
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Validate Excel execution traces")
    parser.add_argument("--trace-id", help="Validate a specific trace ID")
    parser.add_argument("--output", help="Save validation results to JSON file")
    parser.add_argument(
        "--delete", action="store_true", help="Delete invalid traces after confirmation"
    )
    args = parser.parse_args()

    if args.trace_id:
        # Validate single trace
        conn = psycopg2.connect(get_database_url())
        try:
            validations = validate_single_excel_trace(conn, args.trace_id)
            print(f"\n📋 Validation Results for {args.trace_id}:")
            all_valid = True
            for validation in validations:
                print(f"  {validation}")
                if not validation.is_valid:
                    all_valid = False
            print(f"\n🎯 Overall: {'✅ VALID' if all_valid else '❌ INVALID'}")
        finally:
            conn.close()
    else:
        # Validate all Excel traces
        summary = validate_excel_executions(delete_invalid=args.delete)
        print_excel_validation_summary(summary)

        if args.output:
            with open(args.output, "w") as f:
                json.dump(summary, f, indent=2, default=str)
            print(f"\n💾 Results saved to {args.output}")
