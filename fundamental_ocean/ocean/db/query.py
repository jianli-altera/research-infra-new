#!/usr/bin/env python3
"""
Core CLI class for querying the shortcut benchmark database.
"""

import sys
import psycopg2
import psycopg2.extras
from typing import List, Dict, Any, Optional
from datetime import datetime

from fundamental_ocean.ocean.db.helpers import (
    QueryBuilder,
    StatisticsCalculator,
    FieldExclusionHelper,
    OutputFormatter,
    FilterParser,
)


class QueryCLI:
    """Main CLI class for database queries."""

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

        if exclude_fields:
            print(f"   Excluded fields: {', '.join(exclude_fields)}", file=sys.stderr)

        # Calculate and display query-specific statistics
        if results and query_type == "executions":
            stats = StatisticsCalculator.calculate_execution_stats(results)
            self._print_execution_stats(stats)
        elif results and query_type == "verifications":
            stats = StatisticsCalculator.calculate_verification_stats(results)
            self._print_verification_stats(stats)
        elif results and query_type == "raw":
            stats = StatisticsCalculator.calculate_raw_query_stats(results)
            self._print_raw_query_stats(stats)

        print(
            f"   Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            file=sys.stderr,
        )
        print("", file=sys.stderr)  # Empty line for readability

    def _print_execution_stats(self, stats: Dict[str, Any]):
        """Print execution-specific statistics."""
        if "avg_score" in stats:
            print(
                f"   Avg verification score: {stats['avg_score']:.2f} (range: {stats['min_score']:.2f}-{stats['max_score']:.2f})",
                file=sys.stderr,
            )

        if "avg_duration" in stats:
            print(
                f"   Avg duration: {stats['avg_duration'] / 1000:.1f}s (range: {stats['min_duration'] / 1000:.1f}s-{stats['max_duration'] / 1000:.1f}s)",
                file=sys.stderr,
            )

        if "unique_agents" in stats:
            print(f"   Unique agents: {stats['unique_agents']}", file=sys.stderr)

        if "unique_environments" in stats:
            print(
                f"   Unique environments: {stats['unique_environments']}",
                file=sys.stderr,
            )

    def _print_verification_stats(self, stats: Dict[str, Any]):
        """Print verification-specific statistics."""
        if "avg_score" in stats:
            print(
                f"   Avg score: {stats['avg_score']:.2f} (range: {stats['min_score']:.2f}-{stats['max_score']:.2f})",
                file=sys.stderr,
            )

        if "unique_types" in stats:
            print(
                f"   Unique verification types: {stats['unique_types']}",
                file=sys.stderr,
            )

    def _print_raw_query_stats(self, stats: Dict[str, Any]):
        """Print raw query statistics."""
        # Print table information if available
        if "tables_accessed" in stats:
            print(
                f"   Tables accessed: {', '.join(stats['tables_accessed'])}",
                file=sys.stderr,
            )

        if "columns_count" in stats:
            print(f"   Columns returned: {stats['columns_count']}", file=sys.stderr)

        # Try to detect and print statistics for common columns
        if "detected_stats" in stats:
            for stat_name, stat_value in stats["detected_stats"].items():
                print(f"   {stat_name}: {stat_value}", file=sys.stderr)

    def query_executions(
        self,
        where_clause: str = "",
        having_clause: str = "",
        params: tuple = (),
        limit: Optional[int] = None,
        output_format: str = "table",
        exclude_fields: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Query executions with optional filtering."""
        query = QueryBuilder.build_executions_query(
            output_format, where_clause, having_clause, limit
        )

        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            if params:
                cur.execute(query, params)
            else:
                cur.execute(query)
            results = cur.fetchall()

        results_list = [dict(row) for row in results]

        exclude_fields = exclude_fields or []

        if output_format == "json":
            self._enrich_json_results(results_list, exclude_fields)

        # Remove agent_trace_id since we have the full agent_trace object (for all formats)
        if "agent_trace" not in exclude_fields:
            for result in results_list:
                if "agent_trace_id" in result and "agent_trace" in result:
                    del result["agent_trace_id"]

        # Apply field exclusions for non-JSON formats too
        if output_format != "json":
            for result in results_list:
                FieldExclusionHelper.apply_field_exclusions(result, exclude_fields)

        return results_list

    def _enrich_json_results(
        self, results: List[Dict[str, Any]], exclude_fields: List[str]
    ):
        """Enrich JSON results with verification details and apply exclusions."""
        # Fetch full verification details for each trace (unless excluded)
        if "verifications" not in exclude_fields:
            for result in results:
                if result["verification_ids"]:
                    verification_details = self._get_verification_details(
                        result["trace_id"]
                    )
                    result["verifications"] = verification_details
                else:
                    result["verifications"] = []

        # Remove agent_trace_id since we have the full agent_trace object
        if "agent_trace" not in exclude_fields:
            for result in results:
                if "agent_trace_id" in result:
                    del result["agent_trace_id"]

        # Apply field exclusions
        for result in results:
            FieldExclusionHelper.apply_field_exclusions(result, exclude_fields)

    def _get_verification_details(self, trace_id: str) -> List[Dict[str, Any]]:
        """Get full verification details for a trace including verifier agent traces."""
        query = QueryBuilder.build_verification_details_for_trace_query()

        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (trace_id,))
            results = cur.fetchall()

        return [dict(row) for row in results]

    def _is_trace_query_result(self, results: List[Dict[str, Any]]) -> bool:
        """Check if query results are from a trace query that should be enriched."""
        if not results:
            return False

        # Check if the result has the expected fields from a trace query
        first_result = results[0]
        trace_fields = {"trace_id", "verification_ids", "agent_trace"}

        # If all key trace fields are present, this is likely a trace query result
        return all(field in first_result for field in trace_fields)

    def query_verification_details(
        self, where_clause: str = "", params: tuple = (), limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Query detailed verification results with filtering."""
        query = QueryBuilder.build_verification_details_query(where_clause, limit)

        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, params)
            results = cur.fetchall()

        return [dict(row) for row in results]

    def query_tasks(
        self, where_clause: str = "", params: tuple = (), limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Query tasks with filtering."""
        query = QueryBuilder.build_tasks_query(where_clause, limit)

        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            if params:
                cur.execute(query, params)
            else:
                cur.execute(query)
            results = cur.fetchall()

        return [dict(row) for row in results]

    def format_output(
        self, data: List[Dict[str, Any]], output_format: str = "table"
    ) -> str:
        """Format query results for output."""
        return OutputFormatter.format_output(data, output_format)

    def get_table_schema(self, table_name: str) -> List[Dict[str, Any]]:
        """Get schema information for a table."""
        query = QueryBuilder.build_table_schema_query()

        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, (table_name,))
            results = cur.fetchall()

        return [dict(row) for row in results]

    def parse_filter_condition(self, condition: str) -> tuple[str, str]:
        """Parse a filter condition and determine if it should go in WHERE or HAVING clause."""
        return FilterParser.parse_filter_condition(condition)

    def execute_raw_query(self, query: str) -> List[Dict[str, Any]]:
        """Execute a raw SQL query and return results."""
        # Basic safety check - prevent destructive operations
        query_upper = query.strip().upper()
        dangerous_keywords = [
            "DROP",
            "DELETE",
            "INSERT",
            "UPDATE",
            "ALTER",
            "CREATE",
            "TRUNCATE",
        ]

        for keyword in dangerous_keywords:
            if query_upper.startswith(keyword):
                raise ValueError(
                    f"Dangerous operation '{keyword}' not allowed. Only SELECT queries are permitted."
                )

        # Execute the query
        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query)
            results = cur.fetchall()

        # Convert to list of dicts
        return [dict(row) for row in results]

    def get_statistics(self, summary: bool = False) -> Dict[str, Any]:
        """Get statistics about database tables."""
        tables = ["traces", "executions", "tasks", "verifications"]
        stats = {}

        for table in tables:
            query = f"SELECT COUNT(*) as count FROM {table}"
            with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(query)
                result = cur.fetchone()
                stats[table] = result["count"]

        return stats

    def query_generic(
        self,
        query_type: str,
        filter: Optional[str] = None,
        where: Optional[str] = None,
        having: Optional[str] = None,
        params: tuple = (),
        limit: Optional[int] = None,
        exclude_fields: Optional[List[str]] = None,
        output_format: str = "json",
        # For raw queries
        raw_query: Optional[str] = None,
        # For alias queries
        alias_name: Optional[str] = None,
        alias_params: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Generic query method that all commands can use.

        This method provides a unified interface for all query types,
        ensuring consistency between ocean db and ocean select commands.

        Args:
            query_type: Type of query ("executions", "tasks", "verifications", "raw", "alias")
            filter: Combined filter condition (parsed into WHERE/HAVING)
            where: Direct WHERE clause
            having: Direct HAVING clause
            params: Query parameters
            limit: Result limit
            exclude_fields: Fields to exclude from results
            output_format: Output format (json, table, csv)
            raw_query: Raw SQL query (for query_type="raw")
            alias_name: Alias name (for query_type="alias")
            alias_params: Alias parameters (for query_type="alias")

        Returns:
            List of result dictionaries
        """
        # Parse filter if provided and not already split
        if filter and not (where or having):
            where, having = self.parse_filter_condition(filter)

        # Route to appropriate query method
        if query_type == "executions":
            return self.query_executions(
                where_clause=where or "",
                having_clause=having or "",
                params=params,
                limit=limit,
                output_format=output_format,
                exclude_fields=exclude_fields,
            )
        elif query_type == "tasks":
            return self.query_tasks(
                where_clause=where or "", params=params, limit=limit
            )
        elif query_type == "verifications":
            return self.query_verification_details(
                where_clause=where or "", params=params, limit=limit
            )
        elif query_type == "raw":
            if not raw_query:
                raise ValueError("raw_query parameter required for query_type='raw'")
            results = self.execute_raw_query(raw_query)

            # Enrich JSON results for raw queries that return trace data with verifications
            if (
                output_format == "json"
                and results
                and self._is_trace_query_result(results)
            ):
                self._enrich_json_results(results, exclude_fields or [])

            return results
        elif query_type == "alias":
            if not alias_name:
                raise ValueError("alias_name parameter required for query_type='alias'")
            # Import here to avoid circular dependency
            from fundamental_ocean.ocean.db.aliases import AliasManager

            alias_manager = AliasManager()
            alias = alias_manager.get_alias(alias_name)
            if not alias:
                raise ValueError(f"Alias '{alias_name}' not found")
            query = alias.format_query(**(alias_params or {}))
            results = self.execute_raw_query(query)

            # Enrich JSON results for aliases that return trace data with verifications
            if (
                output_format == "json"
                and results
                and self._is_trace_query_result(results)
            ):
                self._enrich_json_results(results, exclude_fields or [])

            return results
        else:
            raise ValueError(f"Unknown query type: {query_type}")
