#!/usr/bin/env python3
"""
Main CLI entry point for the database query tool.
"""

import argparse
import sys
from datetime import datetime
from fundamental_ocean.cli.query_cli import QueryCLI
from fundamental_ocean.cli.examples import show_examples
from fundamental_ocean.cli.config import get_database_url


def main():
    """Main CLI function."""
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
    exec_parser.add_argument(
        "--exclude",
        type=str,
        nargs="*",
        help="Fields to exclude from JSON output. Supports dot notation for nested fields (e.g., --exclude verifications agent_trace.message_history)",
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

    # Raw SQL command
    raw_parser = subparsers.add_parser("raw", help="Execute raw SQL query")
    raw_parser.add_argument("query", help="SQL query to execute")
    raw_parser.add_argument(
        "--format",
        choices=["table", "json", "csv"],
        default="table",
        help="Output format",
    )

    # Schema command
    schema_parser = subparsers.add_parser("schema", help="Show table schema")
    schema_parser.add_argument(
        "table",
        choices=[
            "tasks",
            "traces",
            "agent_traces",
            "verification_results",
            "benchmark_test_cases",
        ],
        help="Table name",
    )

    # Examples command
    subparsers.add_parser("examples", help="Show example queries")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    # Handle commands that don't need database connection
    if args.command == "examples":
        show_examples()
        return

    # Get database connection string for commands that need it
    database_url = get_database_url()
    if not database_url:
        print("❌ Database connection not configured.", file=sys.stderr)
        print(
            "Please set DATABASE_URL environment variable or individual DB_* variables.",
            file=sys.stderr,
        )
        print("See README for configuration details.", file=sys.stderr)
        sys.exit(1)

    cli = QueryCLI(database_url)

    try:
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

            # Handle field exclusions
            exclude_fields = getattr(args, "exclude", None) or []

            results = cli.query_executions(
                where_clause, having_clause, (), args.limit, args.format, exclude_fields
            )

            # Print summary statistics to stderr
            cli.print_query_summary(
                "executions",
                results,
                args.filter or f"{where_clause} {having_clause}".strip(),
                args.limit,
                exclude_fields,
            )

            print(cli.format_output(results, args.format))

        elif args.command == "verifications":
            # For verifications, use simple WHERE clause (no aggregation in this query)
            where_clause = args.where or args.filter or ""
            results = cli.query_verification_details(where_clause, (), args.limit)

            # Print summary statistics to stderr
            cli.print_query_summary("verifications", results, where_clause, args.limit)

            print(cli.format_output(results, args.format))

        elif args.command == "tasks":
            # For tasks, use simple WHERE clause (aggregation handled in query itself)
            where_clause = args.where or args.filter or ""
            results = cli.query_tasks(where_clause, (), args.limit)

            # Print summary statistics to stderr
            cli.print_query_summary("tasks", results, where_clause, args.limit)

            print(cli.format_output(results, args.format))

        elif args.command == "raw":
            # Execute raw SQL query
            results = cli.execute_raw_query(args.query)

            # Print summary
            print("\n📊 Query executed successfully", file=sys.stderr)
            print(f"   Results retrieved: {len(results)}", file=sys.stderr)
            print(
                f"   Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                file=sys.stderr,
            )
            print(file=sys.stderr)

            print(cli.format_output(results, args.format))

    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)
    finally:
        cli.disconnect()


if __name__ == "__main__":
    main()
