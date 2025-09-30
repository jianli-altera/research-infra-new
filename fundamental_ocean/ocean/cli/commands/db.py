"""Database command handlers for Ocean CLI."""

import sys

from fundamental_ocean.ocean.core.ocean import Ocean
from fundamental_ocean.ocean.db.examples import show_examples


def add_db_commands(subparsers):
    """Add 'ocean db' subcommands."""
    db_parser = subparsers.add_parser("db", help="Database query operations")
    db_subparsers = db_parser.add_subparsers(
        dest="db_command", help="Database commands"
    )

    # ocean db executions
    exec_parser = db_subparsers.add_parser("executions", help="Query execution traces")
    exec_parser.add_argument(
        "--filter", help="SQL filter condition (auto-parsed to WHERE/HAVING)"
    )
    exec_parser.add_argument("--where", help="Direct WHERE clause")
    exec_parser.add_argument("--having", help="Direct HAVING clause")
    exec_parser.add_argument("--limit", type=int, help="Limit results")
    exec_parser.add_argument(
        "--format",
        choices=["table", "json", "csv"],
        default="table",
        help="Output format",
    )
    exec_parser.add_argument(
        "--exclude",
        nargs="+",
        help="Fields to exclude from output",
        default=["agent_trace"],
    )

    # ocean db tasks
    task_parser = db_subparsers.add_parser("tasks", help="Query benchmark tasks")
    task_parser.add_argument("--filter", help="SQL filter condition")
    task_parser.add_argument("--where", help="Direct WHERE clause")
    task_parser.add_argument("--limit", type=int, help="Limit results")
    task_parser.add_argument(
        "--format",
        choices=["table", "json", "csv"],
        default="table",
        help="Output format",
    )
    task_parser.add_argument(
        "--exclude", nargs="+", help="Fields to exclude from output", default=[]
    )

    # ocean db verifications
    ver_parser = db_subparsers.add_parser(
        "verifications", help="Query verification results"
    )
    ver_parser.add_argument("--filter", help="SQL filter condition")
    ver_parser.add_argument("--where", help="Direct WHERE clause")
    ver_parser.add_argument("--limit", type=int, help="Limit results")

    # ocean db raw
    raw_parser = db_subparsers.add_parser("raw", help="Execute raw SQL queries")
    raw_parser.add_argument("query", help="SQL query to execute")
    raw_parser.add_argument(
        "--format",
        choices=["table", "json", "csv"],
        default="table",
        help="Output format",
    )

    # ocean db examples
    db_subparsers.add_parser("examples", help="Show example queries")

    # ocean db schema
    schema_parser = db_subparsers.add_parser("schema", help="Show table schema")
    schema_parser.add_argument(
        "table",
        nargs="?",
        choices=["traces", "executions", "tasks", "verifications"],
        help="Table to show schema for",
    )


def handle_db_command(ocean: Ocean, args):
    """Handle 'ocean db' commands."""
    if not args.db_command:
        # Show help for db commands when no subcommand is specified
        print("Usage: ocean db [command]\n")
        print("Commands:")
        print("  executions    Query execution traces")
        print("  tasks         Query benchmark tasks")
        print("  verifications Query verification results")
        print("  examples      Show example queries")
        print("  schema        Show table schemas")
        print("  raw           Execute raw SQL queries")
        print("\nFor more help on a specific command:")
        print("  ocean db [command] --help")
        print("\nExamples:")
        print('  ocean db executions --filter "AVG(vr.score) > 8" --limit 10')
        print("  ocean db tasks --limit 5")
        print("  ocean db schema traces")
        print("  ocean db examples")
        print("  ocean db raw \"SELECT * FROM traces WHERE source = 'user' LIMIT 10\"")
        return

    if args.db_command == "executions":
        # Parse filter into WHERE/HAVING if provided
        where_clause = args.where or ""
        having_clause = args.having or ""

        if args.filter and not (args.where or args.having):
            where_clause, having_clause = ocean.db.parse_filter_condition(args.filter)

        # Query executions
        results = ocean.db.query_executions(
            where_clause=where_clause,
            having_clause=having_clause,
            limit=args.limit,
            output_format=args.format,
            exclude_fields=args.exclude,
        )

        output = ocean.db.format_output(results, args.format)
        print(output)

        ocean.db.print_query_summary(
            "executions",
            results,
            filter_condition=args.filter or where_clause,
            limit=args.limit,
            exclude_fields=args.exclude,
        )

    elif args.db_command == "tasks":
        # Query tasks - build where clause from filter or use direct where
        where_clause = args.where or ""

        if args.filter and not args.where:
            # Convert filter to where clause
            where_clause = args.filter

        results = ocean.db.query_tasks(
            where_clause=where_clause,
            limit=args.limit,
        )

        # Exclude fields if specified
        if args.exclude:
            for row in results:
                for field in args.exclude:
                    row.pop(field, None)

        output = ocean.db.format_output(results, args.format)
        print(output)

        ocean.db.print_query_summary(
            "tasks",
            results,
            filter_condition=args.filter or where_clause,
            limit=args.limit,
            exclude_fields=args.exclude,
        )

    elif args.db_command == "verifications":
        # Parse filter into WHERE clause if provided
        where_clause = args.where or ""

        if args.filter and not args.where:
            where_clause, _ = ocean.db.parse_filter_condition(args.filter)

        # Query verifications
        results = ocean.db.query_verification_details(
            where_clause=where_clause,
            limit=args.limit,
        )

        output = ocean.db.format_output(results, "table")
        print(output)

        ocean.db.print_query_summary(
            "verifications",
            results,
            filter_condition=args.filter or where_clause,
            limit=args.limit,
        )

    elif args.db_command == "examples":
        # Show examples
        show_examples()

    elif args.db_command == "schema":
        # Show schema
        if args.table:
            schema = ocean.db.get_table_schema(args.table)
            print(f"\n📋 Schema for '{args.table}':\n")
            for col in schema:
                print(f"  {col['name']:<30} {col['type']:<20}")
        else:
            # Show all table schemas
            for table in ["traces", "executions", "tasks", "verifications"]:
                schema = ocean.db.get_table_schema(table)
                print(f"\n📋 Schema for '{table}':\n")
                for col in schema:
                    print(f"  {col['name']:<30} {col['type']:<20}")

        # Add statistics
        stats = ocean.db.get_statistics(summary=True)
        print("\n📊 Database Statistics:")
        for table, count in stats.items():
            print(f"  {table}: {count:,} records")

    elif args.db_command == "raw":
        # Execute raw SQL query
        try:
            results = ocean.db.execute_raw_query(args.query)
            output = ocean.db.format_output(results, args.format)
            print(output)

            # Print summary using the standard method
            ocean.db.print_query_summary(
                "raw",
                results,
                filter_condition=f"SQL: {args.query[:100]}{'...' if len(args.query) > 100 else ''}",
                limit=None,
                exclude_fields=None,
            )
        except Exception as e:
            print(f"❌ Error executing query: {e}", file=sys.stderr)
            sys.exit(1)
