#!/usr/bin/env python3
"""
Validates LangGraph traces from the 'longcut' agent stored in PostgreSQL.

Validation Criteria:
1. Structure: Must be a dict with 'runs' array containing at least one run
2. Required fields: Each run must have 'node_name', 'inputs', and 'outputs'
3. Node sequence: First two nodes must be 'agent' → 'tool_selector'
4. Valid nodes: Only allows: agent, tool_selector, chat, tools, should_continue

Invalid traces can be optionally deleted along with their associated records.
"""

import psycopg2
from typing import Dict, List, Any, Optional
from fundamental_ocean.config import get_database_url


def delete_invalid_trace(conn, trace_id: str, agent_name: str = "longcut") -> bool:
    """Delete a trace and its associated records from the database."""
    try:
        with conn.cursor() as cur:
            # First, find the agent_trace_id and trace record
            cur.execute(
                """
                SELECT at.id as agent_trace_id, t.id as trace_id
                FROM agent_traces at
                LEFT JOIN traces t ON t.agent_trace_id = at.id
                WHERE at.trace_id = %s AND at.agent_name = %s
            """,
                (trace_id, agent_name),
            )

            result = cur.fetchone()
            if not result:
                print(f"  ⚠️ Trace {trace_id} not found for deletion")
                return False

            agent_trace_uuid, execution_trace_uuid = result

            # Delete in correct order (child records first)
            deleted_records = []

            # 1. Delete verification results if any
            if execution_trace_uuid:
                cur.execute(
                    "DELETE FROM verification_results WHERE trace_id = %s",
                    (execution_trace_uuid,),
                )
                deleted_count = cur.rowcount
                if deleted_count > 0:
                    deleted_records.append(f"{deleted_count} verification_results")

            # 2. Delete execution trace
            if execution_trace_uuid:
                cur.execute("DELETE FROM traces WHERE id = %s", (execution_trace_uuid,))
                deleted_count = cur.rowcount
                if deleted_count > 0:
                    deleted_records.append(f"{deleted_count} execution trace")

            # 3. Delete agent trace
            cur.execute("DELETE FROM agent_traces WHERE id = %s", (agent_trace_uuid,))
            deleted_count = cur.rowcount
            if deleted_count > 0:
                deleted_records.append(f"{deleted_count} agent trace")

            print(f"  🗑️ Deleted: {', '.join(deleted_records)}")
            return True

    except Exception as e:
        print(f"  ❌ Error deleting trace {trace_id}: {e}")
        return False


class ValidationResult:
    """Container for validation results."""

    def __init__(self, is_valid: bool, message: str, details: Optional[Dict] = None):
        self.is_valid = is_valid
        self.message = message
        self.details = details or {}

    def __str__(self):
        status = "✅" if self.is_valid else "❌"
        return f"{status} {self.message}"


def validate_langgraph_trace_structure(
    trace_id: str, langgraph_trace: Dict
) -> ValidationResult:
    """Validate that langgraph_trace has the correct structure."""

    # Check if it's a dict with 'runs' key
    if not isinstance(langgraph_trace, dict):
        return ValidationResult(
            False, f"langgraph_trace is not a dict, got {type(langgraph_trace)}"
        )

    if "runs" not in langgraph_trace:
        return ValidationResult(
            False,
            "langgraph_trace missing 'runs' key",
            {"keys": list(langgraph_trace.keys())},
        )

    runs = langgraph_trace["runs"]

    # Check if runs is a list
    if not isinstance(runs, list):
        return ValidationResult(False, f"runs is not a list, got {type(runs)}")

    if len(runs) == 0:
        return ValidationResult(False, "runs list is empty")

    return ValidationResult(
        True, f"Structure valid: {len(runs)} runs", {"run_count": len(runs)}
    )


def validate_run_fields(trace_id: str, runs: List[Dict]) -> ValidationResult:
    """Validate that each run has required fields."""
    required_fields = {"node_name", "inputs", "outputs"}

    missing_fields_by_run = []

    for i, run in enumerate(runs):
        if not isinstance(run, dict):
            return ValidationResult(False, f"Run {i} is not a dict, got {type(run)}")

        missing_fields = required_fields - set(run.keys())
        if missing_fields:
            missing_fields_by_run.append(
                {
                    "run_index": i,
                    "missing_fields": list(missing_fields),
                    "available_fields": list(run.keys()),
                }
            )

    if missing_fields_by_run:
        return ValidationResult(
            False,
            f"{len(missing_fields_by_run)} runs missing required fields",
            {"missing_fields_by_run": missing_fields_by_run[:5]},  # Show first 5
        )

    return ValidationResult(
        True, f"All {len(runs)} runs have required fields (node_name, inputs, outputs)"
    )


def validate_node_sequence(trace_id: str, runs: List[Dict]) -> ValidationResult:
    """Validate that first two nodes are 'agent' and 'tool_selector'."""

    if len(runs) < 2:
        return ValidationResult(
            False, f"Not enough runs to validate sequence, got {len(runs)}"
        )

    first_node = runs[0].get("node_name", "MISSING")
    second_node = runs[1].get("node_name", "MISSING")

    expected_sequence = ["agent", "tool_selector"]
    actual_sequence = [first_node, second_node]

    if actual_sequence != expected_sequence:
        return ValidationResult(
            False,
            f"Invalid node sequence: expected {expected_sequence}, got {actual_sequence}",
            {
                "expected": expected_sequence,
                "actual": actual_sequence,
                "first_5_nodes": [run.get("node_name", "MISSING") for run in runs[:5]],
            },
        )

    return ValidationResult(True, f"Valid node sequence: {actual_sequence}")


def validate_node_types(trace_id: str, runs: List[Dict]) -> ValidationResult:
    """Validate that all node_names are from the expected GRAPH_NODES set."""

    expected_nodes = {"agent", "tool_selector", "chat", "tools", "should_continue"}

    actual_nodes = set()
    invalid_nodes = set()

    for run in runs:
        node_name = run.get("node_name")
        if node_name:
            actual_nodes.add(node_name)
            if node_name not in expected_nodes:
                invalid_nodes.add(node_name)

    if invalid_nodes:
        return ValidationResult(
            False,
            f"Found {len(invalid_nodes)} invalid node types: {sorted(invalid_nodes)}",
            {
                "invalid_nodes": sorted(invalid_nodes),
                "expected_nodes": sorted(expected_nodes),
                "actual_nodes": sorted(actual_nodes),
            },
        )

    return ValidationResult(
        True,
        f"All node types valid: {sorted(actual_nodes)}",
        {"node_types": sorted(actual_nodes)},
    )


def validate_single_trace(
    conn, trace_id: str, agent_name: str = "longcut"
) -> List[ValidationResult]:
    """Run all validations on a single trace."""

    # Fetch the trace data
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT trace_id, langgraph_trace 
            FROM agent_traces 
            WHERE trace_id = %s AND agent_name = %s
        """,
            (trace_id, agent_name),
        )

        result = cur.fetchone()
        if not result:
            return [
                ValidationResult(
                    False, f"Trace {trace_id} not found for agent {agent_name}"
                )
            ]

        db_trace_id, langgraph_trace = result

    validations = []

    # 1. Structure validation
    structure_result = validate_langgraph_trace_structure(trace_id, langgraph_trace)
    validations.append(structure_result)

    if not structure_result.is_valid:
        return validations  # Can't continue if structure is invalid

    runs = langgraph_trace["runs"]

    # 2. Field validation
    validations.append(validate_run_fields(trace_id, runs))

    # 3. Node sequence validation
    validations.append(validate_node_sequence(trace_id, runs))

    # 4. Node type validation
    validations.append(validate_node_types(trace_id, runs))

    return validations


def validate_all_longcut_traces(
    connection_string: Optional[str] = None, delete_invalid: bool = False
) -> Dict[str, Any]:
    """Validate all longcut traces in the database."""

    conn_string = connection_string or get_database_url()
    conn = psycopg2.connect(conn_string)

    try:
        # Get all longcut traces
        with conn.cursor() as cur:
            cur.execute("""
                SELECT trace_id, langgraph_trace IS NOT NULL as has_langgraph_data
                FROM agent_traces 
                WHERE agent_name = 'longcut'
                ORDER BY created_at DESC
            """)
            traces = cur.fetchall()

        print(f"🔍 Found {len(traces)} longcut traces")

        # Validation summary
        summary = {
            "total_traces": len(traces),
            "traces_with_data": sum(1 for _, has_data in traces if has_data),
            "traces_without_data": sum(1 for _, has_data in traces if not has_data),
            "validation_results": {},
            "overall_stats": {
                "valid_traces": 0,
                "invalid_traces": 0,
                "deleted_traces": 0,
                "validation_errors": [],
                "deletion_errors": [],
            },
        }

        print(f"📊 {summary['traces_with_data']} traces have langgraph_trace data")
        print(
            f"📊 {summary['traces_without_data']} traces missing langgraph_trace data"
        )

        # Validate each trace with data
        for trace_id, has_data in traces:
            if not has_data:
                continue

            print(f"\n🔍 Validating trace: {trace_id}")
            validations = validate_single_trace(conn, trace_id)

            # Print results
            all_valid = True
            for validation in validations:
                print(f"  {validation}")
                if not validation.is_valid:
                    all_valid = False
                    summary["overall_stats"]["validation_errors"].append(
                        {
                            "trace_id": trace_id,
                            "error": validation.message,
                            "details": validation.details,
                        }
                    )

            summary["validation_results"][trace_id] = {
                "is_valid": all_valid,
                "validations": [
                    {"message": v.message, "is_valid": v.is_valid, "details": v.details}
                    for v in validations
                ],
            }

            if all_valid:
                summary["overall_stats"]["valid_traces"] += 1
            else:
                summary["overall_stats"]["invalid_traces"] += 1

                # Delete invalid trace if requested
                if delete_invalid:
                    print(f"  🗑️ Deleting invalid trace: {trace_id}")
                    if delete_invalid_trace(conn, trace_id):
                        summary["overall_stats"]["deleted_traces"] += 1
                        conn.commit()
                        print(f"  ✅ Successfully deleted {trace_id}")
                    else:
                        conn.rollback()
                        summary["overall_stats"]["deletion_errors"].append(trace_id)
                        print(f"  ❌ Failed to delete {trace_id}")

        return summary

    finally:
        conn.close()


def print_validation_summary(summary: Dict[str, Any]):
    """Print a formatted validation summary."""
    print("\n" + "=" * 60)
    print("📋 VALIDATION SUMMARY")
    print("=" * 60)

    stats = summary["overall_stats"]
    print(f"📊 Total traces analyzed: {summary['total_traces']}")
    print(f"📊 Traces with data: {summary['traces_with_data']}")
    print(f"📊 Traces without data: {summary['traces_without_data']}")
    print(f"✅ Valid traces: {stats['valid_traces']}")
    print(f"❌ Invalid traces: {stats['invalid_traces']}")

    if stats.get("deleted_traces", 0) > 0:
        print(f"🗑️ Deleted invalid traces: {stats['deleted_traces']}")

    if stats.get("deletion_errors"):
        print(f"⚠️ Deletion errors: {len(stats['deletion_errors'])}")

    if stats["validation_errors"]:
        print(f"\n🚨 Validation Errors ({len(stats['validation_errors'])}):")
        for i, error in enumerate(stats["validation_errors"][:5]):  # Show first 5
            print(f"  {i + 1}. {error['trace_id']}: {error['error']}")

        if len(stats["validation_errors"]) > 5:
            print(f"  ... and {len(stats['validation_errors']) - 5} more errors")

    print("=" * 60)
