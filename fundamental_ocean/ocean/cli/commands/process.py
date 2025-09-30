"""Process command handlers for Ocean CLI."""

import sys
from pathlib import Path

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
        job_config = {
            "script": Path(args.script).read_text(),
            "input_schema": Path(args.input_schema).read_text()
            if args.input_schema
            else None,
            "output_schema": args.output_schema,
            "resources": resources,
            "env": env_vars,
            "is_freeform": args.freeform,
        }

        run_id = processor.submit_job(
            manifest=manifest, output_path=args.out, job_config=job_config
        )

        print(f"✅ Submitted processing job: {run_id}")
        print(f"   Input: {args.manifest} ({len(manifest)} entries)")
        print(f"   Output: {args.out}")
        print(f"   Script: {args.script}")
        print(f"\nMonitor progress with: ocean process logs {run_id}")

    elif args.process_command == "logs":
        # Get logs
        logs = processor.get_logs(args.run_id)
        for log in logs:
            print(log)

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
