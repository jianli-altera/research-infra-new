#!/usr/bin/env python3
"""
Core CLI class for querying the shortcut benchmark database.
"""

import json
import sys
import psycopg2
import psycopg2.extras
from typing import List, Dict, Any, Optional, Tuple
from tabulate import tabulate
from datetime import datetime


class QueryCLI:
    def __init__(self, connection_string: str):
        """Initialize CLI with database connection."""
        self.connection_string = connection_string
        self.conn: Optional[psycopg2.extensions.connection] = None

    def connect(self):
        """Connect to the database."""
        try:
            self.conn = psycopg2.connect(self.connection_string)
            self.conn.autocommit = True
            print("✅ Connected to CloudSQL", file=sys.stderr)
        except Exception as e:
            print(f"❌ Failed to connect to CloudSQL: {e}", file=sys.stderr)
            sys.exit(1)

    def disconnect(self):
        """Disconnect from the database."""
        if self.conn:
            self.conn.close()

    def print_query_summary(
        self,
        query_type: str,
        results: List[Dict[str, Any]],
        filter_condition: str = "",
        limit: Optional[int] = None,
        exclude_fields: Optional[List[str]] = None,
    ):
        """Print query summary statistics to stderr."""
        import sys
        from datetime import datetime

        # Basic statistics
        total_results = len(results)

        print("\n📊 Query Summary:", file=sys.stderr)
        print(f"   Query type: {query_type}", file=sys.stderr)
        print(f"   Results retrieved: {total_results:,}", file=sys.stderr)

        if filter_condition:
            print(f"   Filter: {filter_condition}", file=sys.stderr)

        if limit:
            print(f"   Limit applied: {limit:,}", file=sys.stderr)
            if total_results == limit:
                print("   ⚠️  Results may be truncated (hit limit)", file=sys.stderr)

        # Field exclusions
        if exclude_fields:
            print(f"   Excluded fields: {', '.join(exclude_fields)}", file=sys.stderr)

        # Query-specific statistics
        if results and query_type == "executions":
            # Calculate execution-specific stats
            scores = [
                r.get("avg_verification_score", 0)
                for r in results
                if r.get("avg_verification_score") is not None
            ]
            durations = [
                r.get("duration_ms", 0)
                for r in results
                if r.get("duration_ms") is not None
            ]
            agents = [r.get("agent_name", "") for r in results if r.get("agent_name")]
            environments = [
                r.get("code_execution_environment", "")
                for r in results
                if r.get("code_execution_environment")
            ]

            if scores:
                print(
                    f"   Avg verification score: {sum(scores) / len(scores):.2f} (range: {min(scores):.2f}-{max(scores):.2f})",
                    file=sys.stderr,
                )

            if durations:
                avg_duration = sum(durations) / len(durations)
                print(
                    f"   Avg duration: {avg_duration / 1000:.1f}s (range: {min(durations) / 1000:.1f}s-{max(durations) / 1000:.1f}s)",
                    file=sys.stderr,
                )

            if agents:
                unique_agents = len(set(agents))
                print(f"   Unique agents: {unique_agents}", file=sys.stderr)

            if environments:
                unique_envs = len(set(environments))
                print(f"   Unique environments: {unique_envs}", file=sys.stderr)

        elif results and query_type == "verifications":
            # Calculate verification-specific stats
            scores = [r.get("score", 0) for r in results if r.get("score") is not None]
            types = [r.get("type", "") for r in results if r.get("type")]

            if scores:
                print(
                    f"   Avg score: {sum(scores) / len(scores):.2f} (range: {min(scores):.2f}-{max(scores):.2f})",
                    file=sys.stderr,
                )

            if types:
                unique_types = len(set(types))
                print(f"   Unique verification types: {unique_types}", file=sys.stderr)

        print(
            f"   Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            file=sys.stderr,
        )
        print("", file=sys.stderr)  # Empty line for readability

    def query_executions(
        self,
        where_clause: str = "",
        having_clause: str = "",
        params: tuple = (),
        limit: Optional[int] = None,
        output_format: str = "table",
        exclude_fields: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Query executions with optional filtering.

        Args:
            where_clause: SQL WHERE clause (without the WHERE keyword) for non-aggregate conditions
            having_clause: SQL HAVING clause (without the HAVING keyword) for aggregate conditions
            params: Parameters for the WHERE/HAVING clauses
            limit: Maximum number of results to return
            output_format: Output format ('table', 'json', 'csv')
            exclude_fields: List of field names to exclude from JSON output (e.g., ['verifications', 'agent_trace'])
        """
        if output_format == "json":
            # For JSON output, include full agent trace and verification details
            base_query = """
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
        else:
            # For table/csv output, use simpler query
            base_query = """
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
                at.agent_name,
                at.model,
                -- Aggregate verification scores
                ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
                COUNT(vr.verification_id) as verification_count,
                ROUND(MIN(vr.score)::numeric, 2) as min_verification_score,
                ROUND(MAX(vr.score)::numeric, 2) as max_verification_score
            FROM traces t
            LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
            LEFT JOIN verification_results vr ON t.id = vr.trace_id
            """

        if where_clause:
            base_query += f" WHERE {where_clause}"

        if output_format == "json":
            base_query += """
            GROUP BY t.id, t.trace_type, t.task_id, t.benchmark_run_id, t.agent_trace_id,
                     t.code_execution_environment, t.started_at, t.ended_at, t.duration_ms,
                     t.source, t.verification_ids, at.id, at.agent_name, at.trace_id, 
                     at.message_history, at.tools, at.model, at.created_at
            """
        else:
            base_query += """
            GROUP BY t.id, t.trace_type, t.task_id, t.benchmark_run_id, t.agent_trace_id,
                     t.code_execution_environment, t.started_at, t.ended_at, t.duration_ms,
                     t.source, at.agent_name, at.model
            """

        if having_clause:
            base_query += f" HAVING {having_clause}"

        base_query += (
            " ORDER BY avg_verification_score DESC NULLS LAST, t.started_at DESC"
        )

        if limit:
            base_query += f" LIMIT {limit}"

        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(base_query, params)
            results = cur.fetchall()

        # Convert to list of dicts and enrich with verification details for JSON output
        results_list = [dict(row) for row in results]

        if output_format == "json":
            exclude_fields = exclude_fields or []

            # Fetch full verification details for each trace (unless excluded)
            if "verifications" not in exclude_fields:
                for result in results_list:
                    if result["verification_ids"]:
                        verification_details = self._get_verification_details(
                            result["trace_id"]
                        )
                        result["verifications"] = verification_details
                    else:
                        result["verifications"] = []

            # Remove the agent_trace_id since we now have the full agent_trace object (unless agent_trace is excluded)
            if "agent_trace" not in exclude_fields:
                for result in results_list:
                    if "agent_trace_id" in result:
                        del result["agent_trace_id"]

            # Apply field exclusions (supports nested fields with dot notation)
            for result in results_list:
                self._apply_field_exclusions(result, exclude_fields)

        return results_list

    def _get_verification_details(self, trace_id: str) -> List[Dict[str, Any]]:
        """Get full verification details for a trace including verifier agent traces."""
        query = """
        SELECT 
            vr.verification_id,
            vr.trace_id,
            vr.task_id,
            vr.benchmark_run_id,
            vr.type as verification_type,
            vr.score,
            vr.reason,
            vr.output_files,
            vr.started_at,
            vr.ended_at,
            vr.duration_ms,
            vr.metadata,
            -- Full verifier agent trace content
            jsonb_build_object(
                'id', vat.id,
                'agent_name', vat.agent_name,
                'trace_id', vat.trace_id,
                'message_history', vat.message_history,
                'tools', vat.tools,
                'model', vat.model,
                'created_at', vat.created_at
            ) as verifier_agent_trace
        FROM verification_results vr
        LEFT JOIN agent_traces vat ON vr.verifier_trace_id = vat.id
        WHERE vr.trace_id = %s
        ORDER BY vr.verification_id
        """

        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (trace_id,))
            results = cur.fetchall()

        return [dict(row) for row in results]

    def _apply_field_exclusions(self, data: Dict[str, Any], exclude_fields: List[str]):
        """
        Apply field exclusions to a data dictionary, supporting nested fields with dot notation.

        Args:
            data: Dictionary to modify
            exclude_fields: List of field paths to exclude (e.g., ['agent_trace', 'verifications.verifier_agent_trace'])
        """
        for field_path in exclude_fields:
            if "." in field_path:
                # Handle nested field exclusion
                parts = field_path.split(".")
                self._exclude_nested_field(data, parts)
            else:
                # Handle top-level field exclusion
                if field_path in data:
                    del data[field_path]

    def _exclude_nested_field(self, data: Dict[str, Any], field_parts: List[str]):
        """
        Recursively exclude a nested field from data structure.

        Args:
            data: Dictionary to modify
            field_parts: List of field path components (e.g., ['verifications', 'verifier_agent_trace'])
        """
        if len(field_parts) == 1:
            # Base case: remove the field
            field_name = field_parts[0]
            if isinstance(data, dict) and field_name in data:
                del data[field_name]
            elif isinstance(data, list):
                # If data is a list, apply to all items
                for item in data:
                    if isinstance(item, dict) and field_name in item:
                        del item[field_name]
        else:
            # Recursive case: go deeper
            current_field = field_parts[0]
            remaining_parts = field_parts[1:]

            if isinstance(data, dict) and current_field in data:
                if isinstance(data[current_field], list):
                    # Apply to all items in the list
                    for item in data[current_field]:
                        if isinstance(item, dict):
                            self._exclude_nested_field(item, remaining_parts)
                elif isinstance(data[current_field], dict):
                    # Apply to the nested dictionary
                    self._exclude_nested_field(data[current_field], remaining_parts)

    def query_verification_details(
        self, where_clause: str = "", params: tuple = (), limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Query detailed verification results with filtering."""
        base_query = """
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
            at.agent_name,
            at.model
        FROM verification_results vr
        JOIN traces t ON vr.trace_id = t.id
        LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
        """

        if where_clause:
            base_query += f" WHERE {where_clause}"

        base_query += " ORDER BY vr.score DESC, vr.started_at DESC"

        if limit:
            base_query += f" LIMIT {limit}"

        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(base_query, params)
            results = cur.fetchall()

        return [dict(row) for row in results]

    def query_tasks(
        self, where_clause: str = "", params: tuple = (), limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Query tasks with filtering."""
        base_query = """
        SELECT 
            task_id,
            description,
            tags,
            source,
            created_at,
            -- Aggregate execution stats
            COUNT(DISTINCT t.id) as execution_count,
            ROUND(AVG(vr.score)::numeric, 2) as avg_score,
            COUNT(DISTINCT vr.verification_id) as total_verifications
        FROM tasks
        LEFT JOIN traces t ON tasks.task_id = t.task_id
        LEFT JOIN verification_results vr ON t.id = vr.trace_id
        """

        if where_clause:
            base_query += f" WHERE {where_clause}"

        base_query += """
        GROUP BY tasks.task_id, description, tags, source, created_at
        ORDER BY avg_score DESC NULLS LAST, execution_count DESC
        """

        if limit:
            base_query += f" LIMIT {limit}"

        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(base_query, params)
            results = cur.fetchall()

        return [dict(row) for row in results]

    def format_output(
        self, data: List[Dict[str, Any]], output_format: str = "table"
    ) -> str:
        """Format query results for output."""
        if not data:
            return "No results found."

        if output_format == "json":
            return json.dumps(data, indent=2, default=str)
        elif output_format == "csv":
            if not data:
                return ""
            headers = list(data[0].keys())
            csv_lines = [",".join(headers)]
            for row in data:
                csv_lines.append(",".join(str(row.get(h, "")) for h in headers))
            return "\n".join(csv_lines)
        else:  # table format
            return tabulate(data, headers="keys", tablefmt="grid")

    def get_table_schema(self, table_name: str) -> List[Dict[str, Any]]:
        """Get schema information for a table."""
        query = """
        SELECT 
            column_name,
            data_type,
            is_nullable,
            column_default
        FROM information_schema.columns 
        WHERE table_name = %s 
        ORDER BY ordinal_position
        """

        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (table_name,))
            results = cur.fetchall()

        return [dict(row) for row in results]

    def parse_filter_condition(self, condition: str) -> tuple[str, str]:
        """
        Parse a filter condition and determine if it should go in WHERE or HAVING clause.

        Returns:
            tuple: (where_clause, having_clause)
        """
        if not condition:
            return "", ""

        # Check if condition contains aggregate functions or aggregate result aliases
        aggregate_functions = ["AVG(", "COUNT(", "SUM(", "MIN(", "MAX("]
        aggregate_aliases = [
            "avg_verification_score",
            "verification_count",
            "min_verification_score",
            "max_verification_score",
        ]

        # Replace aliases with their actual aggregate functions for HAVING clause
        having_condition = condition
        for alias in aggregate_aliases:
            if alias in condition:
                if alias == "avg_verification_score":
                    having_condition = having_condition.replace(
                        "avg_verification_score", "AVG(vr.score)"
                    )
                elif alias == "verification_count":
                    having_condition = having_condition.replace(
                        "verification_count", "COUNT(vr.verification_id)"
                    )
                elif alias == "min_verification_score":
                    having_condition = having_condition.replace(
                        "min_verification_score", "MIN(vr.score)"
                    )
                elif alias == "max_verification_score":
                    having_condition = having_condition.replace(
                        "max_verification_score", "MAX(vr.score)"
                    )

        # Check if condition contains aggregate functions or aliases
        if any(agg in condition for agg in aggregate_functions) or any(
            alias in condition for alias in aggregate_aliases
        ):
            return "", having_condition
        else:
            return condition, ""
