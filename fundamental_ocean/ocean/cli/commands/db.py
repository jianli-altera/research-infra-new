"""Database command handlers for Ocean CLI."""

import sys

from fundamental_ocean.ocean.core.ocean import Ocean
from fundamental_ocean.ocean.db.examples import show_examples
from fundamental_ocean.ocean.db.aliases import AliasManager
from fundamental_ocean.migration.retrieve_benchmark_run import (
    retrieve_traces_for_benchmark,
)


def show_alias_usage(alias):
    """Show usage information for an alias."""
    required = alias.get_required_params()
    optional = alias.get_optional_params()

    if len(required) == 1:
        # Special syntax for single required parameter
        print(f"\n💡 Usage: ocean db alias {alias.name} <{required[0]}> [options...]")
        print(f"   OR: ocean db alias {alias.name} {required[0]}=<value> [options...]")
    else:
        # Standard key=value syntax
        req_params = " ".join(f"{p}=<value>" for p in required)
        print(f"\n💡 Usage: ocean db alias {alias.name} {req_params} [options...]")

    if optional:
        print(f"   Optional: {' '.join(f'[{p}=<value>]' for p in optional)}")


def parse_alias_params(alias, param_list):
    """Parse parameters for an alias, supporting positional args for single required params.

    Args:
        alias: QueryAlias object
        param_list: List of parameter strings from command line

    Returns:
        Dict of parsed parameters or None if parsing failed
    """
    params = {}
    required_params = alias.get_required_params()

    # Special case: single required parameter can be positional
    if len(required_params) == 1 and len(param_list) > 0 and "=" not in param_list[0]:
        params[required_params[0]] = param_list[0]
        remaining_params = param_list[1:]
    else:
        remaining_params = param_list

    # Parse key=value pairs
    for param_str in remaining_params:
        if "=" not in param_str:
            print(f"❌ Invalid parameter format: {param_str}")
            print("   Parameters should be in key=value format")
            return None
        key, value = param_str.split("=", 1)
        params[key] = value

    # Add defaults for optional parameters
    for param in alias.parameters:
        if param.name not in params and param.default is not None:
            params[param.name] = param.default

    return params


def add_db_commands(subparsers):
    """Add 'ocean db' subcommands."""
    db_parser = subparsers.add_parser("db", help="Database query operations")
    db_subparsers = db_parser.add_subparsers(
        dest="db_command", help="Database commands"
    )

    # ocean db executions
    exec_parser = db_subparsers.add_parser("executions", help="Query execution traces")
    exec_parser.add_argument("--filter", help="SQL filter condition")
    exec_parser.add_argument("--where", help="Direct WHERE clause")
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
        default=[],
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

    # ocean db alias - Execute predefined query aliases
    alias_parser = db_subparsers.add_parser(
        "alias", help="Execute predefined query aliases"
    )
    alias_parser.add_argument(
        "alias_name", nargs="?", help="Name of the alias to execute"
    )
    alias_parser.add_argument(
        "--format",
        choices=["table", "json", "csv"],
        default="table",
        help="Output format",
    )
    alias_parser.add_argument(
        "--list", action="store_true", help="List all available aliases"
    )
    alias_parser.add_argument(
        "--show",
        action="store_true",
        help="Show the query for an alias without executing",
    )

    # ocean db import - Import data from external sources
    import_parser = db_subparsers.add_parser(
        "import", help="Import data from external sources"
    )
    import_subparsers = import_parser.add_subparsers(
        dest="import_type", help="Import commands"
    )

    # ocean db import benchmark
    benchmark_parser = import_subparsers.add_parser(
        "benchmark", help="Import benchmark data from GCS and LangSmith"
    )
    benchmark_parser.add_argument(
        "benchmark_id", help="Benchmark ID (e.g., ca9af7a9_longcut_20251001_160411)"
    )
    benchmark_parser.add_argument(
        "--project",
        default="longcut-benchmark",
        help="LangSmith project name (default: longcut-benchmark)",
    )
    benchmark_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without making changes",
    )
    benchmark_parser.add_argument(
        "--local",
        action="store_true",
        help="Download traces locally in addition to saving to database",
    )
    # Allow arbitrary parameters for the alias
    alias_parser.add_argument(
        "params", nargs="*", help="Parameters for the alias in key=value format"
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
        print("  alias         Execute predefined query aliases")
        print("  import        Import data from external sources")
        print("\nFor more help on a specific command:")
        print("  ocean db [command] --help")
        print("\nExamples:")
        print('  ocean db executions --filter "AVG(vr.score) > 8" --limit 10')
        print("  ocean db tasks --limit 5")
        print("  ocean db schema traces")
        print("  ocean db examples")
        print("  ocean db raw \"SELECT * FROM traces WHERE source = 'user' LIMIT 10\"")
        print("  ocean db alias client-id b8221680_run_20250929_065412_2")
        print("  ocean db alias benchmark-run-id 1d609651_longcut_20251001_181620")
        print("  ocean db alias recent days=3 limit=50")
        print("  ocean db alias --list")
        print("  ocean db import benchmark ca9af7a9_longcut_20251001_160411")
        return

    if args.db_command == "executions":
        # Query executions
        where_clause = ""
        having_clause = ""

        # Parse filter condition if provided
        if args.filter:
            where_clause, having_clause = ocean.db.parse_filter_condition(args.filter)

        # Override with direct where clause if provided
        if args.where:
            where_clause = args.where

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
            filter_condition=args.filter or args.where,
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
        # Query verifications
        where_clause = args.where or ""

        # Convert filter to where clause if provided
        if args.filter and not args.where:
            where_clause = args.filter

        results = ocean.db.query_verification_details(
            where_clause=where_clause, limit=args.limit
        )

        output = ocean.db.format_output(results, args.format)
        print(output)

        ocean.db.print_query_summary(
            "verifications",
            results,
            filter_condition=args.filter or args.where,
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

    elif args.db_command == "alias":
        # Handle alias commands
        alias_manager = AliasManager()

        # List aliases
        if args.list or (not args.alias_name and not args.params):
            aliases = alias_manager.list_aliases()
            if not aliases:
                print("No aliases found.")
                return

            print("\n📋 Available query aliases:\n")
            for alias in sorted(aliases, key=lambda a: a.name):
                print(f"  {alias.name:<20} {alias.description}")
                if alias.parameters:
                    required = [p.name for p in alias.parameters if p.required]
                    optional = [p.name for p in alias.parameters if not p.required]
                    if required:
                        print(f"    Required: {', '.join(required)}")
                    if optional:
                        print(f"    Optional: {', '.join(optional)}")

            print(
                "\n💡 Usage: ocean db alias <alias_name> [param1=value1] [param2=value2] ..."
            )
            print(
                "   Example: ocean db alias client-id client_id=b8221680_run_20250929_065412_2"
            )
            return

        if not args.alias_name:
            print(
                "❌ Please specify an alias name or use --list to see available aliases."
            )
            return

        # Get the alias
        alias = alias_manager.get_alias(args.alias_name)
        if not alias:
            print(f"❌ Alias '{args.alias_name}' not found.")
            print("\n💡 Use 'ocean db alias --list' to see available aliases.")
            return

        # Show query without executing
        if args.show:
            print(f"\n📋 Alias: {alias.name}")
            if alias.description:
                print(f"   Description: {alias.description}")
            print(f"\n   Query:\n{alias.query}")
            if alias.parameters:
                print("\n   Parameters:")
                for param in alias.parameters:
                    req = "required" if param.required else "optional"
                    default = (
                        f" (default: {param.default})"
                        if param.default is not None
                        else ""
                    )
                    print(f"     - {param.name} ({req}){default}: {param.description}")
            return

        # Parse parameters
        params = parse_alias_params(alias, args.params)
        if params is None:
            return

        # Check required parameters
        required_params = alias.get_required_params()
        missing = [p for p in required_params if p not in params]
        if missing:
            print(f"❌ Missing required parameters: {', '.join(missing)}")
            show_alias_usage(alias)
            return

        # Format and execute the query
        try:
            query = alias.format_query(**params)
            results = ocean.db.execute_raw_query(query)

            output = ocean.db.format_output(results, args.format)
            print(output)

            # Print summary
            ocean.db.print_query_summary(
                f"alias '{alias.name}'",
                results,
                filter_condition=f"Parameters: {params}",
                limit=None,
                exclude_fields=None,
            )

        except Exception as e:
            print(f"❌ Error executing alias '{alias.name}': {e}", file=sys.stderr)
            sys.exit(1)

    elif args.db_command == "import":
        # Handle import commands
        if not args.import_type:
            print("Usage: ocean db import [type]\n")
            print("Available import types:")
            print("  benchmark    Import benchmark data from GCS and LangSmith")
            return

        if args.import_type == "benchmark":
            # Import the retrieve function

            # Run the import
            success = retrieve_traces_for_benchmark(
                benchmark_id=args.benchmark_id,
                project=args.project,
                dry_run=args.dry_run,
                local=args.local,
            )

            if not success:
                sys.exit(1)
