#!/usr/bin/env python3
"""Ocean CLI - Main entry point for the Ocean command line interface."""

import sys
import argparse
from pathlib import Path

from fundamental_ocean.ocean.core.ocean import Ocean
from fundamental_ocean.processing.manifest import Manifest


def add_db_commands(subparsers):
    """Add 'ocean db' subcommands."""
    db_parser = subparsers.add_parser("db", help="Database query operations")
    db_subparsers = db_parser.add_subparsers(
        dest="db_command", help="Database commands"
    )

    # Add examples command
    examples_parser = db_subparsers.add_parser("examples", help="Show example queries")

    # Add schema command
    schema_parser = db_subparsers.add_parser("schema", help="Show table schemas")
    schema_parser.add_argument("table", help="Table name to describe")

    # ocean db executions
    exec_parser = db_subparsers.add_parser("executions", help="Query executions")
    exec_parser.add_argument(
        "--filter", help="Filter condition (parsed into WHERE/HAVING)"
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
    exec_parser.add_argument("--exclude", nargs="+", help="Fields to exclude")

    # ocean db tasks
    task_parser = db_subparsers.add_parser("tasks", help="Query tasks")
    task_parser.add_argument("--filter", help="Filter condition")
    task_parser.add_argument("--where", help="Direct WHERE clause")
    task_parser.add_argument("--limit", type=int, help="Limit results")
    task_parser.add_argument(
        "--format",
        choices=["table", "json", "csv"],
        default="table",
        help="Output format",
    )

    # ocean db verifications
    ver_parser = db_subparsers.add_parser(
        "verifications", help="Query verification results"
    )
    ver_parser.add_argument("--filter", help="Filter condition")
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


def add_select_commands(subparsers):
    """Add 'ocean select' subcommands."""
    select_parser = subparsers.add_parser(
        "select", help="Select data and create manifests"
    )
    select_subparsers = select_parser.add_subparsers(
        dest="select_command", help="Selection commands"
    )

    # ocean select executions
    exec_parser = select_subparsers.add_parser(
        "executions", help="Select executions for processing"
    )
    exec_parser.add_argument(
        "--filter", help='Filter condition (e.g., "AVG(vr.score) > 8")'
    )
    exec_parser.add_argument("--where", help="Direct WHERE clause")
    exec_parser.add_argument("--having", help="Direct HAVING clause")
    exec_parser.add_argument("--select", help="Additional fields to select")
    exec_parser.add_argument("--exclude", nargs="+", help="Fields to exclude")
    exec_parser.add_argument("--sample", type=int, help="Number of records to sample")
    exec_parser.add_argument("--seed", type=int, help="Random seed for sampling")
    exec_parser.add_argument("--dataset", required=True, help="Dataset name")
    exec_parser.add_argument(
        "--split", choices=["train", "test", "val"], default="train", help="Data split"
    )
    exec_parser.add_argument(
        "--out-run-id", help="Run ID for manifest (default: timestamp)"
    )
    exec_parser.add_argument(
        "--out", help="Output manifest path (auto-generated if not specified)"
    )

    # ocean select tasks
    task_parser = select_subparsers.add_parser(
        "tasks", help="Select tasks for processing"
    )
    task_parser.add_argument("--filter", help="Filter condition")
    task_parser.add_argument("--where", help="Direct WHERE clause")
    task_parser.add_argument("--having", help="Direct HAVING clause")
    task_parser.add_argument("--select", help="Additional fields to select")
    task_parser.add_argument("--sample", type=int, help="Number of records to sample")
    task_parser.add_argument("--seed", type=int, help="Random seed for sampling")
    task_parser.add_argument("--dataset", required=True, help="Dataset name")
    task_parser.add_argument(
        "--split", choices=["train", "test", "val"], default="train", help="Data split"
    )
    task_parser.add_argument("--out-run-id", help="Run ID for manifest")
    task_parser.add_argument(
        "--out", help="Output manifest path (auto-generated if not specified)"
    )


def add_process_commands(subparsers):
    """Add 'ocean process' subcommands."""
    process_parser = subparsers.add_parser("process", help="Process data on Modal")
    process_subparsers = process_parser.add_subparsers(
        dest="process_command", help="Processing commands"
    )

    # ocean process submit
    submit_parser = process_subparsers.add_parser(
        "submit", help="Submit processing job"
    )
    submit_parser.add_argument("--manifest", required=True, help="Input manifest path")
    submit_parser.add_argument("--script", required=True, help="Processing script path")
    submit_parser.add_argument(
        "--out", required=True, help="Output path (ocean:// URI)"
    )
    submit_parser.add_argument("--input-schema", help="Input schema file")
    submit_parser.add_argument("--output-schema", help="Output schema (for transforms)")
    submit_parser.add_argument(
        "--resources", help="Resources as key=value pairs (cpu=4,mem=8g,gpu=0)"
    )
    submit_parser.add_argument(
        "--env", action="append", help="Environment variable KEY=VALUE"
    )
    submit_parser.add_argument(
        "--env-from", help="File to load environment variables from"
    )
    submit_parser.add_argument(
        "--freeform",
        action="store_true",
        help="Script handles all I/O (no schema transform)",
    )

    # ocean process logs
    logs_parser = process_subparsers.add_parser("logs", help="Get processing logs")
    logs_parser.add_argument("run_id", help="Processing run ID")

    # ocean process list
    list_parser = process_subparsers.add_parser("list", help="List processing runs")
    list_parser.add_argument(
        "--limit", type=int, default=20, help="Maximum runs to show"
    )


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="ocean", description="Ocean - Data lake and ETL pipeline for ML research"
    )

    # Global options
    parser.add_argument("--profile", help="Configuration profile to use")
    parser.add_argument(
        "--config", help="Path to config file (default: ~/.ocean/config.toml)"
    )

    # Add subcommands
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    add_db_commands(subparsers)
    add_select_commands(subparsers)
    add_process_commands(subparsers)

    # Parse arguments
    args = parser.parse_args()

    if not args.command:
        # Show comprehensive help when no command is specified
        print("Ocean - Data lake and ETL pipeline for ML research\n")
        print("Usage: ocean [command] [options]\n")
        print("Commands:")
        print("  db       Database query operations (formerly standalone CLI)")
        print("  select   Select data and create manifests for processing")
        print("  process  Process data on Modal using custom scripts")
        print("\nDatabase Commands (ocean db ...):")
        print("  executions    Query execution traces with SQL filtering")
        print("  tasks         Query benchmark tasks")
        print("  verifications Query verification results")
        print("  examples      Show example queries")
        print("  schema        Show table schemas")
        print("  raw           Execute raw SQL queries directly")
        print("\nProcessing Pipeline (ocean select/process ...):")
        print("  select executions  Create manifest from execution queries")
        print("  select tasks       Create manifest from task queries")
        print("  process submit     Submit processing job to Modal")
        print("  process logs       View processing job logs")
        print("  process list       List recent processing jobs")
        print("\nExamples:")
        print('  ocean db executions --filter "AVG(vr.score) > 8" --limit 10')
        print(
            "  ocean select executions --filter 'AVG(vr.score) > 8' --dataset myproject --out manifest.jsonl"
        )
        print(
            "  ocean process submit --manifest manifest.jsonl --script process.py --out ocean://output/"
        )
        print("\nFor more help on a specific command:")
        print("  ocean [command] --help")
        print("  ocean [command] [subcommand] --help")
        sys.exit(0)

    # Initialize Ocean
    config_path = Path(args.config) if args.config else None
    ocean = Ocean(profile=args.profile, config_path=config_path)

    try:
        # Handle commands
        if args.command == "db":
            handle_db_command(ocean, args)
        elif args.command == "select":
            handle_select_command(ocean, args)
        elif args.command == "process":
            handle_process_command(ocean, args)
        else:
            parser.print_help()
            sys.exit(1)

    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        ocean.close()


def handle_db_command(ocean: Ocean, args):
    """Handle 'ocean db' commands."""
    if not args.db_command:
        # Show help for db commands when no subcommand is specified
        print("Usage: ocean db [command] [options]\n")
        print("Database query operations for Ocean data pipeline\n")
        print("Commands:")
        print("  executions    Query execution traces")
        print("  tasks         Query tasks")
        print("  verifications Query verification results")
        print("  examples      Show example queries")
        print("  schema        Show table schemas")
        print("  raw           Execute raw SQL queries")
        print("\nFor more help on a specific command:")
        print("  ocean db [command] --help")
        print("\nExamples:")
        print('  ocean db executions --filter "AVG(vr.score) > 8" --limit 10')
        print("  ocean db tasks --limit 10")
        print("  ocean db schema traces")
        print("  ocean db examples")
        print("  ocean db raw \"SELECT * FROM traces WHERE source = 'user' LIMIT 10\"")
        return

    if args.db_command == "examples":
        # Show examples
        from fundamental_ocean.ocean.db.examples import show_examples

        show_examples()
        return

    if args.db_command == "schema":
        # Show table schema
        schema = ocean.db.get_table_schema(args.table)
        if not schema:
            print(f"❌ Table '{args.table}' not found", file=sys.stderr)
            sys.exit(1)

        print(f"\nSchema for table: {args.table}")
        print("-" * 80)
        for col in schema:
            nullable = "" if col["is_nullable"] == "NO" else " (nullable)"
            print(f"{col['column_name']:30} {col['data_type']:20}{nullable}")
        return

    if args.db_command == "executions":
        # Query executions
        results = ocean.db.query_executions(
            where_clause=args.where or "",
            having_clause=args.having or "",
            limit=args.limit,
            output_format=args.format,
            exclude_fields=args.exclude,
        )

        # Format and print results
        output = ocean.db.format_output(results, args.format)
        print(output)

        # Print summary
        ocean.db.print_query_summary(
            "executions",
            results,
            filter_condition=args.filter or args.where or args.having or "",
            limit=args.limit,
            exclude_fields=args.exclude,
        )

    elif args.db_command == "tasks":
        # Query tasks
        results = ocean.db.query_tasks(where_clause=args.where or "", limit=args.limit)

        output = ocean.db.format_output(results, args.format)
        print(output)

    elif args.db_command == "verifications":
        # Query verifications
        results = ocean.db.query_verification_details(
            where_clause=args.where or "", limit=args.limit
        )

        output = ocean.db.format_output(results, args.format)
        print(output)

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


def handle_select_command(ocean: Ocean, args):
    """Handle 'ocean select' commands."""
    if not args.select_command:
        print("❌ No select command specified", file=sys.stderr)
        sys.exit(1)

    if args.select_command == "executions":
        # Select executions
        manifest = ocean.select.select_executions(
            filter=args.filter,
            where=args.where,
            having=args.having,
            select=args.select,
            exclude=args.exclude,
            sample=args.sample,
            seed=args.seed,
            dataset=args.dataset,
            split=args.split,
            out_run_id=args.out_run_id,
        )

    elif args.select_command == "tasks":
        # Select tasks
        manifest = ocean.select.select_tasks(
            filter=args.filter,
            where=args.where,
            having=args.having,
            select=args.select,
            sample=args.sample,
            seed=args.seed,
            dataset=args.dataset,
            split=args.split,
            out_run_id=args.out_run_id,
        )
    else:
        print(f"❌ Unknown select command: {args.select_command}", file=sys.stderr)
        sys.exit(1)

    # Determine output path
    if args.out:
        output_path = args.out
    else:
        # Auto-generate path using Ocean filesystem
        from fundamental_ocean.ocean.core.filesystem import OceanFilesystem

        fs = OceanFilesystem(ocean.config, ocean.profile)

        # Construct manifest path
        output_path = fs.construct_uri(
            template="manifests",
            dataset=args.dataset,
            split=args.split,
            filename=f"{manifest.run_id}.jsonl",
        )
        # Ensure it ends with the filename
        if not output_path.endswith(".jsonl"):
            output_path = f"{output_path}/{manifest.run_id}.jsonl"

    # Save manifest
    manifest.save(output_path)

    # Print summary
    stats = manifest.stats()
    print(f"✅ Created manifest: {output_path}")
    print(f"   Run ID: {manifest.run_id}")
    print(f"   Entries: {stats['entry_count']:,}")
    print(f"   Total size: {stats['total_mb']:.2f} MB")
    print(f"   Unique tasks: {stats['unique_tasks']}")
    if stats["sources"]:
        print(f"   Sources: {', '.join(stats['sources'])}")

    # Show physical path if using ocean:// URI
    if str(output_path).startswith("ocean://"):
        from fundamental_ocean.ocean.core.filesystem import OceanFilesystem

        fs = OceanFilesystem(ocean.config, ocean.profile)
        physical_path = fs.resolve_uri(output_path)
        print(f"   Physical path: {physical_path}")


def handle_process_command(ocean: Ocean, args):
    """Handle 'ocean process' commands."""
    if not args.process_command:
        print("❌ No process command specified", file=sys.stderr)
        sys.exit(1)

    # Import processor
    from fundamental_ocean.processing.modal_processor import ModalProcessor

    processor = ModalProcessor(ocean.config, ocean.profile)

    if args.process_command == "submit":
        # Load manifest
        manifest = Manifest.load(args.manifest)

        # Parse resources
        resources = {}
        if args.resources:
            for pair in args.resources.split(","):
                key, value = pair.split("=")
                # Convert numeric values
                if key in ["cpu", "gpu"]:
                    resources[key] = int(value)
                else:
                    resources[key] = value

        # Parse environment variables
        env_vars = {}
        if args.env:
            for env_pair in args.env:
                key, value = env_pair.split("=", 1)
                env_vars[key] = value

        # Submit job
        result = processor.submit(
            manifest=manifest,
            script=args.script,
            output_path=args.out,
            input_schema=args.input_schema,
            output_schema=args.output_schema,
            resources=resources,
            env_vars=env_vars,
            env_from=args.env_from,
            freeform=args.freeform,
        )

        print(f"✅ Job submitted: {result['run_id']}")
        print(f"   Status: {result['status']}")
        print(f"   Modal function: {result['modal_function_id']}")

    elif args.process_command == "logs":
        # Get logs
        logs = processor.logs(args.run_id)
        print(logs)

    elif args.process_command == "list":
        # List runs
        runs = processor.list_runs(limit=args.limit)

        if not runs:
            print("No processing runs found")
        else:
            print(f"Recent processing runs (limit: {args.limit}):")
            for run in runs:
                print(f"\n  Run ID: {run['run_id']}")
                print(f"  Status: {run['status']}")
                print(f"  Submitted: {run['submitted_at']}")
                if "completed_at" in run:
                    print(f"  Completed: {run['completed_at']}")


if __name__ == "__main__":
    main()
