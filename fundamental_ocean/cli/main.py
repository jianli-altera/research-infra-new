"""Ocean CLI - Complete typer-based interface."""

import sys
import json
from pathlib import Path
from typing import Optional
import typer
from typing_extensions import Annotated
from rich.console import Console
from rich.table import Table
from rich import box

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.core.dataset_manager import DatasetManager
from fundamental_ocean.cli.format import format_output

app = typer.Typer(
    name="ocean",
    help="Ocean SDK - Query and manage ML benchmark data",
    add_completion=False,
)

console = Console()

# Global options
ProfileOption = Annotated[
    Optional[str],
    typer.Option("--profile", help="Configuration profile to use"),
]
ConfigOption = Annotated[
    Optional[Path],
    typer.Option("--config", help="Path to config file"),
]


# ============================================================================
# QUERY COMMANDS
# ============================================================================


@app.command("executions")
def query_executions(
    benchmark_run_id: Annotated[
        Optional[str], typer.Option("--benchmark-run", "-r")
    ] = None,
    task_id: Annotated[Optional[str], typer.Option("--task")] = None,
    agent_name: Annotated[Optional[str], typer.Option("--agent")] = None,
    environment: Annotated[Optional[str], typer.Option("--env")] = None,
    min_score: Annotated[Optional[float], typer.Option("--min-score")] = None,
    filter: Annotated[Optional[str], typer.Option("--filter", "-f")] = None,
    limit: Annotated[Optional[int], typer.Option("--limit", "-n")] = None,
    format: Annotated[str, typer.Option("--format")] = "json",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Query execution traces."""
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.executions.query(
            benchmark_run_id=benchmark_run_id,
            task_id=task_id,
            agent_name=agent_name,
            environment=environment,
            min_score=min_score,
            filter=filter,
            limit=limit,
        )

        output = format_output(results, format)
        typer.echo(output)

        if results:
            typer.echo(f"\n✓ Found {len(results)} executions", err=True)


@app.command("tasks")
def query_tasks(
    task_id: Annotated[Optional[str], typer.Option("--task")] = None,
    source: Annotated[Optional[str], typer.Option("--source")] = None,
    split: Annotated[Optional[str], typer.Option("--split")] = None,
    filter: Annotated[Optional[str], typer.Option("--filter", "-f")] = None,
    limit: Annotated[Optional[int], typer.Option("--limit", "-n")] = None,
    format: Annotated[str, typer.Option("--format")] = "json",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Query benchmark tasks."""
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.tasks.query(
            task_id=task_id,
            source=source,
            split=split,
            filter=filter,
            limit=limit,
        )

        output = format_output(results, format)
        typer.echo(output)

        if results:
            typer.echo(f"\n✓ Found {len(results)} tasks", err=True)


@app.command("verifications")
def query_verifications(
    trace_id: Annotated[Optional[str], typer.Option("--trace")] = None,
    task_id: Annotated[Optional[str], typer.Option("--task")] = None,
    benchmark_run_id: Annotated[
        Optional[str], typer.Option("--benchmark-run", "-r")
    ] = None,
    min_score: Annotated[Optional[float], typer.Option("--min-score")] = None,
    filter: Annotated[Optional[str], typer.Option("--filter", "-f")] = None,
    limit: Annotated[Optional[int], typer.Option("--limit", "-n")] = None,
    format: Annotated[str, typer.Option("--format")] = "json",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Query verification results."""
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.verifications.query(
            trace_id=trace_id,
            task_id=task_id,
            benchmark_run_id=benchmark_run_id,
            min_score=min_score,
            filter=filter,
            limit=limit,
        )

        output = format_output(results, format)
        typer.echo(output)

        if results:
            typer.echo(f"\n✓ Found {len(results)} verifications", err=True)


@app.command("raw")
def raw_sql(
    query: Annotated[str, typer.Argument(help="SQL query to execute")],
    format: Annotated[str, typer.Option("--format")] = "json",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Execute raw SQL query."""
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.db.execute(query)

        output = format_output(results, format)
        typer.echo(output)

        if results:
            typer.echo(f"\n✓ Returned {len(results)} rows", err=True)


@app.command("count")
def count_executions(
    benchmark_run_id: Annotated[
        Optional[str], typer.Option("--benchmark-run", "-r")
    ] = None,
    agent_name: Annotated[Optional[str], typer.Option("--agent")] = None,
    min_score: Annotated[Optional[float], typer.Option("--min-score")] = None,
    filter: Annotated[Optional[str], typer.Option("--filter", "-f")] = None,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Count executions matching filters."""
    with Ocean(profile=profile, config_path=config) as ocean:
        count = ocean.executions.count(
            benchmark_run_id=benchmark_run_id,
            agent_name=agent_name,
            min_score=min_score,
            filter=filter,
        )

        typer.echo(f"{count}")


# ============================================================================
# LIST COMMANDS
# ============================================================================

list_app = typer.Typer(help="List datasets, manifests, and other resources")
app.add_typer(list_app, name="list")


@list_app.command("datasets")
def list_datasets(
    format: Annotated[str, typer.Option("--format")] = "table",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """List all datasets."""
    with Ocean(profile=profile, config_path=config) as ocean:
        dm = DatasetManager(ocean.config, ocean.profile)
        datasets = dm.list_datasets()

        if format == "json":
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
            typer.echo(json.dumps(output, indent=2))
        else:
            if not datasets:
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


@list_app.command("manifests")
def list_manifests(
    dataset: Annotated[Optional[str], typer.Option("--dataset")] = None,
    split: Annotated[Optional[str], typer.Option("--split")] = None,
    format: Annotated[str, typer.Option("--format")] = "table",
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """List manifests."""
    with Ocean(profile=profile, config_path=config) as ocean:
        dm = DatasetManager(ocean.config, ocean.profile)
        manifests = dm.list_manifests(dataset=dataset, split=split)

        if format == "json":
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
            typer.echo(json.dumps(output, indent=2))
        elif format == "detailed":
            if not manifests:
                typer.echo("No manifests found")
                return

            for manifest in manifests:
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
            if not manifests:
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


@list_app.command("manifest-details")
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

        # Determine if identifier is URI or run ID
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


def main():
    """Main entry point."""
    try:
        app()
    except KeyboardInterrupt:
        typer.echo("\n\nInterrupted", err=True)
        sys.exit(130)
    except Exception as e:
        typer.echo(f"Error: {e}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
