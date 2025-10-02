"""List command handlers for Ocean CLI."""

import json

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.core.dataset_manager import DatasetManager
from fundamental_ocean.cli.utils import console, create_table


def add_list_commands(subparsers):
    """Add 'ocean list' subcommands."""
    list_parser = subparsers.add_parser("list", help="List datasets and manifests")
    list_subparsers = list_parser.add_subparsers(
        dest="list_command", help="List operations"
    )

    # ocean list datasets
    datasets_parser = list_subparsers.add_parser("datasets", help="List all datasets")
    datasets_parser.add_argument(
        "--format", choices=["table", "json"], default="table", help="Output format"
    )

    # ocean list manifests
    manifests_parser = list_subparsers.add_parser("manifests", help="List manifests")
    manifests_parser.add_argument("--dataset", help="Filter by dataset name")
    manifests_parser.add_argument(
        "--split", choices=["train", "test", "val"], help="Filter by split"
    )
    manifests_parser.add_argument(
        "--format",
        choices=["table", "json", "detailed"],
        default="table",
        help="Output format",
    )

    # ocean list manifest-details
    details_parser = list_subparsers.add_parser(
        "manifest-details", help="Show detailed manifest information"
    )
    details_parser.add_argument(
        "identifier", help="Manifest URI (ocean://... or gs://...) or run ID"
    )
    details_parser.add_argument(
        "--dataset", help="Dataset name (required if using run ID)"
    )
    details_parser.add_argument(
        "--split",
        choices=["train", "test", "val"],
        default="train",
        help="Split name (default: train, required if using run ID)",
    )


def handle_list_command(ocean: Ocean, args):
    """Handle 'ocean list' commands."""
    if not args.list_command:
        print("Usage: ocean list [command]\n")
        print("Commands:")
        print("  datasets          List all datasets")
        print("  manifests         List manifests")
        print("  manifest-details  Show detailed manifest information")
        print("\nExamples:")
        print("  ocean list datasets")
        print("  ocean list manifests --dataset sft-demo")
        print("  ocean list manifests --format detailed")
        print("  ocean list manifest-details 2025-09-30T15-35-44Z --dataset sft-demo")
        print("\nFor more help:")
        print("  ocean list [command] --help")
        return

    dm = DatasetManager(ocean.config, ocean.profile)

    if args.list_command == "datasets":
        datasets = dm.list_datasets()

        if args.format == "json":
            output = []
            for dataset in datasets:
                output.append(
                    {
                        "name": dataset.name,
                        "splits": dataset.splits,
                        "manifest_count": dataset.manifest_count,
                        "total_entries": dataset.total_entries,
                        "total_size_mb": dataset.total_size_mb,
                        "created_at": dataset.created_at.isoformat()
                        if dataset.created_at
                        else None,
                        "latest_manifest": dataset.latest_manifest,
                    }
                )
            print(json.dumps(output, indent=2))
        else:
            # Table format
            if not datasets:
                print("No datasets found")
                return

            table = create_table("📊 Datasets in Ocean")

            # Add columns
            table.add_column("Dataset", style="yellow", no_wrap=True)
            table.add_column("Splits", style="magenta")
            table.add_column("Manifests", justify="right", style="green")
            table.add_column("Entries", justify="right", style="blue")
            table.add_column("Size (MB)", justify="right", style="cyan")

            # Add rows
            for dataset in datasets:
                splits_str = ", ".join(dataset.splits) if dataset.splits else "none"
                table.add_row(
                    dataset.name,
                    splits_str,
                    str(dataset.manifest_count),
                    str(dataset.total_entries),
                    f"{dataset.total_size_mb:.2f}",
                )

            console.print(table)
            console.print(f"\n[bold]Total:[/bold] {len(datasets)} datasets")

    elif args.list_command == "manifests":
        manifests = dm.list_manifests(dataset=args.dataset, split=args.split)

        if args.format == "json":
            output = []
            for manifest in manifests:
                output.append(
                    {
                        "uri": manifest.uri,
                        "run_id": manifest.run_id,
                        "dataset": manifest.dataset,
                        "split": manifest.split,
                        "entry_count": manifest.entry_count,
                        "total_size_mb": manifest.total_size_mb,
                        "created_at": manifest.created_at.isoformat(),
                        "query": manifest.query,
                    }
                )
            print(json.dumps(output, indent=2))

        elif args.format == "detailed":
            if not manifests:
                print("No manifests found")
                return

            for manifest in manifests:
                print(f"\n📄 Manifest: {manifest.run_id}")
                print(f"   URI: {manifest.uri}")
                print(f"   Dataset: {manifest.dataset} ({manifest.split})")
                print(f"   Entries: {manifest.entry_count}")
                print(f"   Size: {manifest.total_size_mb:.2f} MB")
                print(
                    f"   Created: {manifest.created_at.strftime('%Y-%m-%d %H:%M:%S')}"
                )
                if manifest.query:
                    print(f"   Query: {manifest.query}")
                print(
                    f"\n   View details: ocean list manifest-details {manifest.run_id} --dataset {manifest.dataset} --split {manifest.split}"
                )

        else:
            # Table format
            if not manifests:
                print("No manifests found")
                return

            table = create_table("📑 Manifests")

            # Add columns
            table.add_column(
                "Run ID", style="yellow", overflow="ellipsis", no_wrap=True
            )
            table.add_column("Dataset", style="magenta")
            table.add_column("Split", style="green")
            table.add_column("Entries", justify="right", style="blue")
            table.add_column("Size (MB)", justify="right", style="cyan")
            table.add_column("Created", style="dim")

            # Add rows
            for manifest in manifests:
                created_str = manifest.created_at.strftime("%Y-%m-%d %H:%M")
                table.add_row(
                    manifest.run_id,
                    manifest.dataset,
                    manifest.split,
                    str(manifest.entry_count),
                    f"{manifest.total_size_mb:.2f}",
                    created_str,
                )

            console.print(table)
            console.print(f"\n[bold]Total:[/bold] {len(manifests)} manifests")
            console.print(
                "\n💡 [dim]Tip: View details with:[/dim] ocean list manifest-details <RUN_ID> --dataset <DATASET>"
            )
            console.print(
                "    [dim]Or use --format detailed to see URIs and commands[/dim]"
            )

    elif args.list_command == "manifest-details":
        # Determine if identifier is a URI or run ID
        identifier = args.identifier

        if identifier.startswith("ocean://") or identifier.startswith("gs://"):
            # It's a full URI
            manifest_uri = identifier
        else:
            # It's a run ID - construct the URI
            if not args.dataset:
                print("❌ Error: --dataset is required when using run ID")
                print(
                    f"\nUsage: ocean list manifest-details {identifier} --dataset <dataset-name>"
                )
                print(
                    f"   Or: ocean list manifest-details ocean://staging/<dataset>/<split>/manifests/{identifier}.jsonl"
                )
                return

            manifest_uri = f"ocean://staging/{args.dataset}/{args.split}/manifests/{identifier}.jsonl"
            print(f"📍 Resolved to: {manifest_uri}\n")

        details = dm.get_manifest_details(manifest_uri)

        if "error" in details:
            print(f"❌ Error: {details['error']}")
            return

        print(f"\n📋 Manifest Details: {details['run_id']}\n")
        print(f"URI: {details['manifest']}")
        print(f"Created: {details['created_at']}")
        print(f"Dataset: {details['dataset']} ({details['split']})")
        print(f"Query: {details['query'] or 'N/A'}")

        stats = details["stats"]
        print("\n📊 Statistics:")
        print(f"   Entries: {stats['entry_count']}")
        print(f"   Total size: {stats['total_mb']:.2f} MB")
        print(f"   Unique tasks: {stats['unique_tasks']}")

        breakdown = details["breakdown"]

        if breakdown["by_source"]:
            print("\n📁 By Source:")
            for source, count in breakdown["by_source"].items():
                print(f"   {source}: {count}")

        if breakdown["by_model"]:
            print("\n🤖 By Model:")
            for model, count in breakdown["by_model"].items():
                print(f"   {model}: {count}")

        if breakdown["score_distribution"]:
            print("\n📈 Score Distribution:")
            for score, count in sorted(breakdown["score_distribution"].items()):
                print(f"   Score {score}: {count} entries")

        if breakdown["by_task"] and len(breakdown["by_task"]) <= 10:
            print("\n📝 By Task:")
            for task_id, count in list(breakdown["by_task"].items())[:10]:
                print(f"   {task_id}: {count}")
        elif breakdown["by_task"]:
            print(f"\n📝 Tasks: {len(breakdown['by_task'])} unique tasks")
