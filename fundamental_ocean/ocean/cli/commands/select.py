"""Select command handlers for Ocean CLI."""

import sys
from datetime import datetime

from fundamental_ocean.ocean.core.ocean import Ocean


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


def handle_select_command(ocean: Ocean, args):
    """Handle 'ocean select' commands."""
    if not args.select_command:
        print("❌ No select command specified", file=sys.stderr)
        sys.exit(1)

    # Create manifest based on command
    try:
        if args.select_command == "executions":
            manifest = ocean.select.select_executions(
                filter=args.filter,
                sample=args.sample,
                dataset=args.dataset,
                split=args.split,
                out_run_id=args.out_run_id,
            )
        elif args.select_command == "tasks":
            manifest = ocean.select.select_tasks(
                filter=args.filter,
                sample=args.sample,
                dataset=args.dataset,
                split=args.split,
                out_run_id=args.out_run_id,
            )
        else:
            print(f"❌ Unknown select command: {args.select_command}", file=sys.stderr)
            sys.exit(1)
    except Exception as e:
        import traceback

        print(f"❌ Error: {e}", file=sys.stderr)
        print("\nFull traceback:", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)

    # Determine output path
    if args.out:
        output_path = args.out
    else:
        # Auto-generate path using Ocean filesystem
        from fundamental_ocean.ocean.core.filesystem import OceanFilesystem

        fs = OceanFilesystem(ocean.config, ocean.profile)

        # Show raw path construction if requested
        if args.raw_paths:
            print("\n🔨 Path Construction Details:")
            print("   Template: manifests")
            print(
                f"   Template pattern: {ocean.profile_config.templates.get('manifests', 'NOT FOUND')}"
            )
            print("   Variables:")
            print(f"     - dataset: {args.dataset}")
            print(f"     - split: {args.split}")
            print(f"     - filename: {manifest.run_id}.jsonl")
            print(f"     - date: {datetime.now().strftime('%Y-%m-%d')}")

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

        if args.raw_paths:
            print(f"   Constructed path: {output_path}")

    # Save manifest
    manifest.save(output_path)

    # Print summary
    stats = manifest.stats()
    print(f"✅ Created manifest: {output_path}")
    print(f"   Run ID: {manifest.run_id}")
    print(f"   Entries: {stats['entry_count']}")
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

    # Show raw entry paths if requested
    if args.raw_paths and manifest.entries:
        print("\n📍 Sample Entry Paths:")
        for i, entry in enumerate(manifest.entries[:3]):
            print(f"\n   Entry {i + 1}:")
            print(f"     Ocean URI: {entry.uri}")
            physical_entry_path = fs.resolve_uri(entry.uri)
            print(f"     Physical path: {physical_entry_path}")
            print(f"     Metadata: {entry.meta}")
