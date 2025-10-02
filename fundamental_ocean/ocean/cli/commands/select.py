"""Select command handlers for Ocean CLI."""

import sys

from fundamental_ocean.ocean.core.ocean import Ocean
from fundamental_ocean.ocean.cli.commands.unified_handler import handle_unified_query


def add_select_commands(subparsers):
    """Add 'ocean select' subcommands."""
    select_parser = subparsers.add_parser(
        "select", help="Select data and create manifests"
    )
    select_subparsers = select_parser.add_subparsers(
        dest="select_command", help="Select operations"
    )

    # ocean select executions
    exec_parser = select_subparsers.add_parser(
        "executions", help="Select executions for processing"
    )
    exec_parser.add_argument("--filter", help="SQL filter condition", required=True)
    exec_parser.add_argument("--sample", type=int, help="Number of records to sample")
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
    exec_parser.add_argument(
        "--raw-paths", action="store_true", help="Show raw path construction details"
    )

    # ocean select tasks
    task_parser = select_subparsers.add_parser(
        "tasks", help="Select tasks for processing"
    )
    task_parser.add_argument("--filter", help="SQL filter condition", required=True)
    task_parser.add_argument("--sample", type=int, help="Number of records to sample")
    task_parser.add_argument("--dataset", required=True, help="Dataset name")
    task_parser.add_argument(
        "--split", choices=["train", "test", "val"], default="train", help="Data split"
    )
    task_parser.add_argument("--out-run-id", help="Run ID for manifest")
    task_parser.add_argument(
        "--out", help="Output manifest path (auto-generated if not specified)"
    )
    task_parser.add_argument(
        "--raw-paths", action="store_true", help="Show raw path construction details"
    )

    # ocean select verifications
    ver_parser = select_subparsers.add_parser(
        "verifications", help="Select verification results for processing"
    )
    ver_parser.add_argument("--filter", help="SQL filter condition", required=True)
    ver_parser.add_argument("--sample", type=int, help="Number of records to sample")
    ver_parser.add_argument("--seed", type=int, help="Random seed for sampling")
    ver_parser.add_argument("--dataset", required=True, help="Dataset name")
    ver_parser.add_argument(
        "--split", choices=["train", "test", "val"], default="train", help="Data split"
    )
    ver_parser.add_argument("--out-run-id", help="Run ID for manifest")
    ver_parser.add_argument(
        "--out", help="Output manifest path (auto-generated if not specified)"
    )
    ver_parser.add_argument(
        "--raw-paths", action="store_true", help="Show raw path construction details"
    )

    # ocean select raw
    raw_parser = select_subparsers.add_parser(
        "raw", help="Select data using raw SQL query"
    )
    raw_parser.add_argument("query", help="SQL query to execute")
    raw_parser.add_argument("--sample", type=int, help="Number of records to sample")
    raw_parser.add_argument("--seed", type=int, help="Random seed for sampling")
    raw_parser.add_argument("--dataset", required=True, help="Dataset name")
    raw_parser.add_argument(
        "--split", choices=["train", "test", "val"], default="train", help="Data split"
    )
    raw_parser.add_argument("--out-run-id", help="Run ID for manifest")
    raw_parser.add_argument(
        "--out", help="Output manifest path (auto-generated if not specified)"
    )

    # ocean select alias
    alias_parser = select_subparsers.add_parser(
        "alias", help="Select data using predefined query alias"
    )
    alias_parser.add_argument("alias_name", help="Name of the alias to use")
    alias_parser.add_argument(
        "params", nargs="*", help="Parameters for the alias in key=value format"
    )
    alias_parser.add_argument("--sample", type=int, help="Number of records to sample")
    alias_parser.add_argument("--seed", type=int, help="Random seed for sampling")
    alias_parser.add_argument("--dataset", required=True, help="Dataset name")
    alias_parser.add_argument(
        "--split", choices=["train", "test", "val"], default="train", help="Data split"
    )
    alias_parser.add_argument("--out-run-id", help="Run ID for manifest")
    alias_parser.add_argument(
        "--out", help="Output manifest path (auto-generated if not specified)"
    )


def handle_select_command(ocean: Ocean, args):
    """Handle 'ocean select' commands."""
    if not args.select_command:
        print("❌ No select command specified", file=sys.stderr)
        sys.exit(1)

    # Use the unified handler
    handle_unified_query(ocean, args, mode="manifest")
