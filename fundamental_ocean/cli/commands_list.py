"""List commands for datasets and manifests."""

import json
from typing import Optional
import typer  # type: ignore
from typing_extensions import Annotated
from rich.console import Console  # type: ignore
from rich.table import Table  # type: ignore
from rich import box  # type: ignore

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.core.dataset_manager import DatasetManager
from fundamental_ocean.cli.types import ProfileOption, ConfigOption

app = typer.Typer(
    help="List datasets, manifests, and other resources", no_args_is_help=True
)
console = Console()


@app.command("datasets")
def datasets(
    format: Annotated[str, typer.Option("--format")] = "table",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """List all datasets."""
    with Ocean(profile=profile, config_path=config) as ocean:
        dm = DatasetManager(ocean.config, ocean.profile)
        dataset_list = dm.list_datasets()

        if format == "json":
            output = []
            for dataset in dataset_list:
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
            typer.echo(json.dumps(output, indent=2))
        else:
            if not dataset_list:
                typer.echo("No datasets found")
                return

            table = Table(
                title="📊 Datasets in Ocean",
                show_header=True,
                header_style="bold cyan",
                box=box.SIMPLE,
            )

            table.add_column("Dataset", style="yellow", no_wrap=True)
            table.add_column("Splits", style="magenta")
            table.add_column("Manifests", justify="right", style="green")
            table.add_column("Entries", justify="right", style="blue")
            table.add_column("Size (MB)", justify="right", style="cyan")

            for dataset in dataset_list:
                splits_str = ", ".join(dataset.splits) if dataset.splits else "none"
                table.add_row(
                    dataset.name,
                    splits_str,
                    str(dataset.manifest_count),
                    str(dataset.total_entries),
                    f"{dataset.total_size_mb:.2f}",
                )

            console.print(table)
            console.print(f"\n[bold]Total:[/bold] {len(dataset_list)} datasets")


@app.command("manifests")
def manifests(
    dataset: Annotated[Optional[str], typer.Option("--dataset")] = None,
    split: Annotated[Optional[str], typer.Option("--split")] = None,
    format: Annotated[str, typer.Option("--format")] = "table",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """List manifests."""
    with Ocean(profile=profile, config_path=config) as ocean:
        dm = DatasetManager(ocean.config, ocean.profile)
        manifest_list = dm.list_manifests(dataset=dataset, split=split)

        if format == "json":
            output = []
            for manifest in manifest_list:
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
            typer.echo(json.dumps(output, indent=2))
        elif format == "detailed":
            if not manifest_list:
                typer.echo("No manifests found")
                return

            for manifest in manifest_list:
                typer.echo(f"\n📄 Manifest: {manifest.run_id}")
                typer.echo(f"   URI: {manifest.uri}")
                typer.echo(f"   Dataset: {manifest.dataset} ({manifest.split})")
                typer.echo(f"   Entries: {manifest.entry_count}")
                typer.echo(f"   Size: {manifest.total_size_mb:.2f} MB")
                typer.echo(
                    f"   Created: {manifest.created_at.strftime('%Y-%m-%d %H:%M:%S')}"
                )
                if manifest.query:
                    typer.echo(f"   Query: {manifest.query}")
        else:
            if not manifest_list:
                typer.echo("No manifests found")
                return

            table = Table(
                title="📑 Manifests",
                show_header=True,
                header_style="bold cyan",
                box=box.SIMPLE,
            )

            table.add_column(
                "Run ID", style="yellow", overflow="ellipsis", no_wrap=True
            )
            table.add_column("Dataset", style="magenta")
            table.add_column("Split", style="green")
            table.add_column("Entries", justify="right", style="blue")
            table.add_column("Size (MB)", justify="right", style="cyan")
            table.add_column("Created", style="dim")

            for manifest in manifest_list:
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
            console.print(f"\n[bold]Total:[/bold] {len(manifest_list)} manifests")


@app.command("manifest-details")
def manifest_details(
    identifier: Annotated[str, typer.Argument(help="Manifest URI or run ID")],
    dataset: Annotated[Optional[str], typer.Option("--dataset")] = None,
    split: Annotated[str, typer.Option("--split")] = "train",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Show detailed manifest information."""
    with Ocean(profile=profile, config_path=config) as ocean:
        dm = DatasetManager(ocean.config, ocean.profile)

        if identifier.startswith("ocean://") or identifier.startswith("gs://"):
            manifest_uri = identifier
        else:
            if not dataset:
                typer.echo(
                    "❌ Error: --dataset is required when using run ID", err=True
                )
                raise typer.Exit(1)

            manifest_uri = (
                f"ocean://staging/{dataset}/{split}/manifests/{identifier}.jsonl"
            )
            typer.echo(f"📍 Resolved to: {manifest_uri}\n")

        details = dm.get_manifest_details(manifest_uri)

        if "error" in details:
            typer.echo(f"❌ Error: {details['error']}", err=True)
            raise typer.Exit(1)

        typer.echo(f"\n📋 Manifest Details: {details['run_id']}\n")
        typer.echo(f"URI: {details['manifest']}")
        typer.echo(f"Created: {details['created_at']}")
        typer.echo(f"Dataset: {details['dataset']} ({details['split']})")
        typer.echo(f"Query: {details['query'] or 'N/A'}")

        stats = details["stats"]
        typer.echo("\n📊 Statistics:")
        typer.echo(f"   Entries: {stats['entry_count']}")
        typer.echo(f"   Total size: {stats['total_mb']:.2f} MB")
        typer.echo(f"   Unique tasks: {stats['unique_tasks']}")

        breakdown = details["breakdown"]

        if breakdown["by_source"]:
            typer.echo("\n📁 By Source:")
            for source, count in breakdown["by_source"].items():
                typer.echo(f"   {source}: {count}")

        if breakdown["by_model"]:
            typer.echo("\n🤖 By Model:")
            for model, count in breakdown["by_model"].items():
                typer.echo(f"   {model}: {count}")

        if breakdown["score_distribution"]:
            typer.echo("\n📈 Score Distribution:")
            for score, count in sorted(breakdown["score_distribution"].items()):
                typer.echo(f"   Score {score}: {count} entries")
