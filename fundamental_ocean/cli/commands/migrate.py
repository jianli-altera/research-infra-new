"""Migration command handlers for Ocean CLI."""

import sys
import fundamental_ocean.utils.modal_utils as modal_utils  # type: ignore

from fundamental_ocean.core.ocean import Ocean


MODAL_DASHBOARD_URL = "https://modal.com/apps/fundamental-ocean-cron"


def _print_job_launched(job_name: str, call):
    """Print standardized job launch message."""
    print(f"✅ {job_name} job launched!")
    print(f"   Function ID: {call.object_id}")
    print(f"   Monitor progress at: {MODAL_DASHBOARD_URL}")


def add_migrate_commands(subparsers):
    """Add 'ocean migrate' subcommands."""
    migrate_parser = subparsers.add_parser("migrate", help="Run data migration jobs")
    migrate_subparsers = migrate_parser.add_subparsers(
        dest="migrate_command", help="Migration commands"
    )

    # ocean migrate langsmith
    langsmith_parser = migrate_subparsers.add_parser(
        "langsmith", help="Manually trigger LangSmith to CloudSQL migration"
    )
    langsmith_parser.add_argument(
        "--hours",
        type=int,
        default=5,
        help="Number of hours of data to process (default: 5)",
    )
    langsmith_parser.add_argument(
        "--project",
        default="longcut-benchmark",
        help="LangSmith project name (default: longcut-benchmark)",
    )
    langsmith_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would be processed without making changes",
    )

    # ocean migrate longcut
    longcut_parser = migrate_subparsers.add_parser(
        "longcut", help="Manually trigger Longcut GCS to CloudSQL migration"
    )
    longcut_parser.add_argument(
        "--hours",
        type=int,
        default=5,
        help="Number of hours of data to process (default: 5)",
    )
    longcut_parser.add_argument(
        "--bucket",
        help="GCS bucket name (default: from environment)",
    )
    longcut_parser.add_argument(
        "--max-workers",
        type=int,
        default=30,
        help="Maximum parallel workers (default: 30)",
    )
    longcut_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would be processed without making changes",
    )

    # ocean migrate shortcut
    shortcut_parser = migrate_subparsers.add_parser(
        "shortcut", help="Manually trigger Shortcut GCS to CloudSQL migration"
    )
    shortcut_parser.add_argument(
        "--hours",
        type=int,
        default=5,
        help="Number of hours of data to process (default: 5)",
    )
    shortcut_parser.add_argument(
        "--bucket",
        help="GCS bucket name (default: shortcut-bg-task)",
    )
    shortcut_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would be processed without making changes",
    )

    # ocean migrate verification
    verification_parser = migrate_subparsers.add_parser(
        "verification", help="Manually trigger programmatic verification migration"
    )
    verification_parser.add_argument(
        "--hours",
        type=int,
        default=5,
        help="Number of hours of data to process (default: 5)",
    )
    verification_parser.add_argument(
        "--batch-size",
        type=int,
        default=1000,
        help="Batch size for processing (default: 1000)",
    )
    verification_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would be processed without making changes",
    )


def handle_migrate_command(ocean: Ocean, args):
    """Handle 'ocean migrate' commands."""
    if not args.migrate_command:
        # Show help for migrate commands when no subcommand is specified
        print("Usage: ocean migrate [command]\n")
        print("Commands:")
        print("  langsmith     Manually trigger LangSmith to CloudSQL migration")
        print("  longcut       Manually trigger Longcut GCS to CloudSQL migration")
        print("  shortcut      Manually trigger Shortcut GCS to CloudSQL migration")
        print("  verification  Manually trigger programmatic verification migration")
        print("\nFor more help on a specific command:")
        print("  ocean migrate [command] --help")
        print("\nExamples:")
        print("  ocean migrate langsmith --hours 24")
        print("  ocean migrate longcut --hours 48 --dry-run")
        return

    try:
        if args.migrate_command == "langsmith":
            _run_langsmith_migration(args)
        elif args.migrate_command == "longcut":
            _run_longcut_migration(args)
        elif args.migrate_command == "shortcut":
            _run_shortcut_migration(args)
        elif args.migrate_command == "verification":
            _run_verification_migration(args)
        else:
            print(
                f"❌ Unknown migrate command: {args.migrate_command}", file=sys.stderr
            )
            sys.exit(1)
    except Exception as e:
        print(f"❌ Migration failed: {e}", file=sys.stderr)
        sys.exit(1)


def _run_langsmith_migration(args):
    """Launch LangSmith to CloudSQL migration job."""
    print(f"🚀 Launching LangSmith migration job for the past {args.hours} hours...")

    try:
        # Get reference to the deployed Modal function
        langsmith_fn = modal_utils.Function.from_name(
            "fundamental-ocean-cron", "langsmith_to_cloudsql"
        )

        # Call the function with custom parameters
        print("📊 Parameters:")
        print(f"   Hours: {args.hours}")
        print(f"   Project: {args.project}")
        print(f"   Dry run: {args.dry_run}")

        # Launch the job asynchronously
        call = langsmith_fn.spawn(
            hours=args.hours, project=args.project, dry_run=args.dry_run
        )

        _print_job_launched("LangSmith migration", call)

    except Exception as e:
        print(f"❌ Failed to run LangSmith migration: {e}")
        raise


def _run_longcut_migration(args):
    """Launch Longcut GCS to CloudSQL migration job."""
    print(f"🚀 Launching Longcut GCS migration job for the past {args.hours} hours...")

    try:
        # Get reference to the deployed Modal function
        longcut_fn = modal_utils.Function.from_name(
            "fundamental-ocean-cron", "longcut_gcs_to_cloudsql"
        )

        # Call the function with custom parameters
        print("📊 Parameters:")
        print(f"   Hours: {args.hours}")
        if args.bucket:
            print(f"   Bucket: {args.bucket}")
        print(f"   Max workers: {args.max_workers}")
        print(f"   Dry run: {args.dry_run}")

        call = longcut_fn.spawn(
            hours=args.hours,
            bucket=args.bucket,
            max_workers=args.max_workers,
            dry_run=args.dry_run,
        )

        _print_job_launched("Longcut migration", call)

    except Exception as e:
        print(f"❌ Failed to run Longcut migration: {e}")
        raise


def _run_shortcut_migration(args):
    """Launch Shortcut GCS to CloudSQL migration job."""
    print(f"🚀 Launching Shortcut GCS migration job for the past {args.hours} hours...")

    try:
        # Get reference to the deployed Modal function
        shortcut_fn = modal_utils.Function.from_name(
            "fundamental-ocean-cron", "shortcut_gcs_to_cloudsql"
        )

        # Call the function with custom parameters
        print("📊 Parameters:")
        print(f"   Hours: {args.hours}")
        if args.bucket:
            print(f"   Bucket: {args.bucket}")
        print(f"   Dry run: {args.dry_run}")

        call = shortcut_fn.spawn(
            hours=args.hours, bucket=args.bucket, dry_run=args.dry_run
        )

        _print_job_launched("Shortcut migration", call)

    except Exception as e:
        print(f"❌ Failed to run Shortcut migration: {e}")
        raise


def _run_verification_migration(args):
    """Launch programmatic verification migration job."""
    print(
        f"🚀 Launching programmatic verification migration job for the past {args.hours} hours..."
    )

    try:
        # Get reference to the deployed Modal function
        verification_fn = modal_utils.Function.from_name(
            "fundamental-ocean-cron", "programmatic_verification_to_cloudsql"
        )

        # Call the function with custom parameters
        print("📊 Parameters:")
        print(f"   Hours: {args.hours}")
        print(f"   Batch size: {args.batch_size}")
        print(f"   Dry run: {args.dry_run}")

        call = verification_fn.spawn(
            hours=args.hours, batch_size=args.batch_size, dry_run=args.dry_run
        )

        _print_job_launched("Programmatic verification", call)

    except Exception as e:
        print(f"❌ Failed to run verification migration: {e}")
        raise
