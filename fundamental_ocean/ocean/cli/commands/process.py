"""Process command handlers for Ocean CLI."""

import sys

from fundamental_ocean.ocean.core.ocean import Ocean
from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.processing.modal_processor import ModalProcessor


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
    submit_parser.add_argument(
        "--script",
        required=True,
        help="Processing script path (must define a process() function)",
    )
    submit_parser.add_argument(
        "--out",
        help="Output path (ocean:// URI or cloud storage URI). "
        "Defaults to ocean://staging/{dataset}/{split}/processed/{run_id}/",
    )
    submit_parser.add_argument(
        "--packages",
        action="append",
        help="Additional pip packages (e.g., --packages torch==2.0.0 --packages transformers)",
    )
    submit_parser.add_argument(
        "--resources", help="Resources as key=value pairs (cpu=4,mem=8g,gpu=0)"
    )
    submit_parser.add_argument(
        "--env", action="append", help="Environment variable KEY=VALUE"
    )
    submit_parser.add_argument(
        "--env-from", help="File to load environment variables from (.env file)"
    )

    # ocean process logs
    logs_parser = process_subparsers.add_parser("logs", help="Get processing logs")
    logs_parser.add_argument("run_id", help="Processing run ID")

    # ocean process list
    list_parser = process_subparsers.add_parser("list", help="List processing runs")
    list_parser.add_argument(
        "--limit", type=int, default=20, help="Maximum runs to show"
    )


def handle_process_command(ocean: Ocean, args):
    """Handle 'ocean process' commands."""
    if not args.process_command:
        print("❌ No process command specified", file=sys.stderr)
        sys.exit(1)

    # Import processor
    processor = ModalProcessor(ocean.config, ocean.profile)

    if args.process_command == "submit":
        # Load manifest
        manifest = Manifest.load(args.manifest)
        # Track the source path so we can pass it to Modal
        manifest._source_path = args.manifest

        # Parse resources
        resources = {}
        if args.resources:
            for r in args.resources.split(","):
                k, v = r.split("=")
                resources[k] = v

        # Parse environment
        env_vars = {}
        if args.env:
            for e in args.env:
                k, v = e.split("=", 1)
                env_vars[k] = v

        if args.env_from:
            with open(args.env_from) as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        k, v = line.split("=", 1)
                        env_vars[k] = v

        # Submit job
        result = processor.submit(
            manifest=manifest,
            script=args.script,
            output_path=args.out,
            packages=args.packages,
            resources=resources,
            env_vars=env_vars,
            env_from=args.env_from,
        )

        run_id = result["run_id"]

        print(f"✅ Submitted processing job: {run_id}")
        print(f"   Input: {args.manifest} ({len(manifest)} entries)")
        print(f"   Output: {args.out}")
        print(f"   Script: {args.script}")
        print(f"\nMonitor progress with: ocean process logs {run_id}")

    elif args.process_command == "logs":
        # Get logs
        logs_output = processor.logs(args.run_id)
        print(logs_output)

    elif args.process_command == "list":
        # List runs
        runs = processor.list_runs(limit=args.limit)
        if not runs:
            print("No processing runs found")
            return

        print("\n📋 Recent Processing Runs:\n")
        print(f"{'Run ID':<40} {'Status':<10} {'Created':<20} {'Duration':<10}")
        print("-" * 90)

        for run in runs:
            duration = run.get("duration", "N/A")
            if isinstance(duration, (int, float)):
                duration = f"{duration:.1f}s"
            print(
                f"{run['run_id']:<40} {run['status']:<10} "
                f"{run['created_at']:<20} {duration:<10}"
            )
