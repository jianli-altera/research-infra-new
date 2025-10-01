#!/usr/bin/env python3
"""Ocean CLI - Main entry point for the Ocean command line interface."""

import sys
import argparse
from pathlib import Path

from fundamental_ocean.ocean.core.ocean import Ocean

# Import command modules
from fundamental_ocean.ocean.cli.commands.db import add_db_commands, handle_db_command
from fundamental_ocean.ocean.cli.commands.select import (
    add_select_commands,
    handle_select_command,
)
from fundamental_ocean.ocean.cli.commands.process import (
    add_process_commands,
    handle_process_command,
)
from fundamental_ocean.ocean.cli.commands.list import (
    add_list_commands,
    handle_list_command,
)
from fundamental_ocean.ocean.cli.commands.migrate import (
    add_migrate_commands,
    handle_migrate_command,
)


def show_main_help():
    """Show comprehensive help when no command is specified."""
    print("Ocean - Data lake and ETL pipeline for ML research\n")
    print("Usage: ocean [command] [options]\n")
    print("Commands:")
    print("  db       Database query operations (formerly standalone CLI)")
    print("  select   Select data and create manifests for processing")
    print("  process  Process data on Modal using custom scripts")
    print("  list     List datasets and manifests")
    print("  migrate  Run data migration jobs on Modal")
    print("\nDatabase Commands (ocean db ...):")
    print("  executions    Query execution traces with SQL filtering")
    print("  tasks         Query benchmark tasks")
    print("  verifications Query verification results")
    print("  examples      Show example queries")
    print("  schema        Show table schemas")
    print("  raw           Execute raw SQL queries directly")
    print("  alias         Execute predefined query aliases")
    print("\nProcessing Pipeline (ocean select/process ...):")
    print("  select executions  Create manifest from execution queries")
    print("  select tasks       Create manifest from task queries")
    print("  process submit     Submit processing job to Modal")
    print("  process logs       View processing job logs")
    print("  process list       List recent processing jobs")
    print("\nDataset Management (ocean list ...):")
    print("  list datasets          List all datasets in staging")
    print("  list manifests         List manifests (with filters)")
    print("  list manifest-details  Show detailed manifest info")
    print("\nMigration Commands (ocean migrate ...):")
    print("  langsmith     Run LangSmith to CloudSQL migration")
    print("  longcut       Run Longcut GCS to CloudSQL migration")
    print("  shortcut      Run Shortcut GCS to CloudSQL migration")
    print("  verification  Run programmatic verification migration")
    print("  all           Run all migration jobs in sequence")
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
    add_list_commands(subparsers)
    add_migrate_commands(subparsers)

    # Parse arguments
    args = parser.parse_args()

    if not args.command:
        show_main_help()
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
        elif args.command == "list":
            handle_list_command(ocean, args)
        elif args.command == "migrate":
            handle_migrate_command(ocean, args)
        else:
            parser.print_help()
            sys.exit(1)

    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        ocean.close()


if __name__ == "__main__":
    main()
