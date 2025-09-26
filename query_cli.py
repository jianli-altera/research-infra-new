#!/usr/bin/env python3
"""
CLI tool for querying the shortcut benchmark database with SQL filtering capabilities.
"""

import argparse
import json
import sys
import psycopg2
import psycopg2.extras
from typing import List, Dict, Any, Optional
from tabulate import tabulate
from config import CLOUDSQL_CONNECTION_STRING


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
            print("✅ Connected to CloudSQL")
        except Exception as e:
            print(f"❌ Failed to connect to CloudSQL: {e}")
            sys.exit(1)

    def disconnect(self):
        """Disconnect from the database."""
        if self.conn:
            self.conn.close()

    def query_executions(
        self,
        where_clause: str = "",
        having_clause: str = "",
        params: tuple = (),
        limit: Optional[int] = None,
        output_format: str = "table",
    ) -> List[Dict[str, Any]]:
        """
        Query executions with optional filtering.

        Args:
            where_clause: SQL WHERE clause (without the WHERE keyword) for non-aggregate conditions
            having_clause: SQL HAVING clause (without the HAVING keyword) for aggregate conditions
            params: Parameters for the WHERE/HAVING clauses
            limit: Maximum number of results to return
            output_format: Output format ('table', 'json', 'csv')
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
            # Fetch full verification details for each trace
            for result in results_list:
                if result["verification_ids"]:
                    verification_details = self._get_verification_details(
                        result["trace_id"]
                    )
                    result["verifications"] = verification_details
                else:
                    result["verifications"] = []

                # Remove the agent_trace_id since we now have the full agent_trace object
                if "agent_trace_id" in result:
                    del result["agent_trace_id"]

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

    def show_examples(self):
        """Show example queries."""
        examples = """
Example Usage:

1. Find executions with high average verification scores:
   python query_cli.py executions --filter "AVG(vr.score) > 9" --limit 10
   OR: python query_cli.py executions --filter "avg_verification_score > 9" --limit 10

2. Find executions for a specific task:
   python query_cli.py executions --filter "t.task_id = 'Task_35'" --limit 5

3. Find executions by agent and environment:
   python query_cli.py executions --filter "at.agent_name = 'shortcut' AND t.code_execution_environment = 'excel'"

4. Find verification results with scores above 9:
   python query_cli.py verifications --filter "vr.score > 9" --limit 20

5. Find tasks with high average scores:
   python query_cli.py tasks --filter "AVG(vr.score) > 8" --limit 10

6. Find executions with long duration:
   python query_cli.py executions --filter "t.duration_ms > 30000" --limit 10

7. Find recent executions:
   python query_cli.py executions --filter "t.started_at > NOW() - INTERVAL '7 days'" --limit 20

8. Find executions with multiple conditions (aggregate + non-aggregate):
   python query_cli.py executions --where "t.code_execution_environment = 'excel'" --having "AVG(vr.score) > 8"

9. Export results to JSON:
   python query_cli.py executions --filter "AVG(vr.score) > 9" --format json > results.json

10. Get CSV output:
    python query_cli.py verifications --filter "vr.score > 8" --format csv > verifications.csv

Available table aliases in filter conditions:
- t: traces table
- at: agent_traces table  
- vr: verification_results table
- tasks: tasks table (for tasks query)

Common columns for filtering:
NON-AGGREGATE (use in --filter or --where):
- t.task_id, t.benchmark_run_id, t.duration_ms, t.code_execution_environment
- at.agent_name, at.model
- vr.score, vr.type, vr.verification_id

AGGREGATE (use in --filter or --having):
- AVG(vr.score), COUNT(vr.verification_id), MIN(vr.score), MAX(vr.score)
- avg_verification_score, verification_count, min_verification_score, max_verification_score

Advanced Usage:
- Use --filter for simple conditions (automatically determines WHERE vs HAVING)
- Use --where and --having separately for complex queries with both types of conditions
- Combine multiple conditions with AND, OR, parentheses
        """
        print(examples)


def main():
    parser = argparse.ArgumentParser(
        description="Query shortcut benchmark database with SQL filtering",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Executions command
    exec_parser = subparsers.add_parser("executions", help="Query execution traces")
    exec_parser.add_argument(
        "--filter",
        type=str,
        help="Filter condition (automatically determines WHERE vs HAVING)",
    )
    exec_parser.add_argument(
        "--where", type=str, help="SQL WHERE clause for non-aggregate conditions"
    )
    exec_parser.add_argument(
        "--having", type=str, help="SQL HAVING clause for aggregate conditions"
    )
    exec_parser.add_argument("--limit", type=int, help="Maximum number of results")
    exec_parser.add_argument(
        "--format",
        choices=["table", "json", "csv"],
        default="table",
        help="Output format",
    )

    # Verifications command
    ver_parser = subparsers.add_parser(
        "verifications", help="Query verification results"
    )
    ver_parser.add_argument("--filter", type=str, help="Filter condition")
    ver_parser.add_argument("--where", type=str, help="SQL WHERE clause")
    ver_parser.add_argument("--limit", type=int, help="Maximum number of results")
    ver_parser.add_argument(
        "--format",
        choices=["table", "json", "csv"],
        default="table",
        help="Output format",
    )

    # Tasks command
    task_parser = subparsers.add_parser("tasks", help="Query tasks")
    task_parser.add_argument("--filter", type=str, help="Filter condition")
    task_parser.add_argument("--where", type=str, help="SQL WHERE clause")
    task_parser.add_argument("--limit", type=int, help="Maximum number of results")
    task_parser.add_argument(
        "--format",
        choices=["table", "json", "csv"],
        default="table",
        help="Output format",
    )

    # Schema command
    schema_parser = subparsers.add_parser("schema", help="Show table schema")
    schema_parser.add_argument(
        "table",
        choices=["tasks", "traces", "agent_traces", "verification_results"],
        help="Table name",
    )

    # Examples command
    subparsers.add_parser("examples", help="Show example queries")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    cli = QueryCLI(CLOUDSQL_CONNECTION_STRING)

    try:
        if args.command == "examples":
            cli.show_examples()
            return

        cli.connect()

        if args.command == "schema":
            results = cli.get_table_schema(args.table)
            print(f"\nSchema for table '{args.table}':")
            print(cli.format_output(results, "table"))

        elif args.command == "executions":
            # Handle filter parsing
            where_clause = args.where or ""
            having_clause = args.having or ""

            if args.filter:
                parsed_where, parsed_having = cli.parse_filter_condition(args.filter)
                where_clause = where_clause or parsed_where
                having_clause = having_clause or parsed_having

            results = cli.query_executions(
                where_clause, having_clause, (), args.limit, args.format
            )
            print(cli.format_output(results, args.format))

        elif args.command == "verifications":
            # For verifications, use simple WHERE clause (no aggregation in this query)
            where_clause = args.where or args.filter or ""
            results = cli.query_verification_details(where_clause, (), args.limit)
            print(cli.format_output(results, args.format))

        elif args.command == "tasks":
            # For tasks, use simple WHERE clause (aggregation handled in query itself)
            where_clause = args.where or args.filter or ""
            results = cli.query_tasks(where_clause, (), args.limit)
            print(cli.format_output(results, args.format))

    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)
    finally:
        cli.disconnect()


if __name__ == "__main__":
    main()
