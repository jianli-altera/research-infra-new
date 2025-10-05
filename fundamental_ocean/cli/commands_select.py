"""Select commands for creating manifests."""

import random
from typing import Optional
import typer  # type: ignore
from typing_extensions import Annotated

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.cli.types import ProfileOption, ConfigOption
from fundamental_ocean.cli.manifest_utils import (
    create_entries_from_executions,
    create_entries_from_tasks,
    create_entries_from_verifications,
    create_entries_from_raw,
)

app = typer.Typer(
    help="Select data and create manifests for processing", no_args_is_help=True
)


@app.command("executions")
def executions(
    dataset: Annotated[str, typer.Option("--dataset", help="Dataset name")],
    benchmark_run_id: Annotated[
        Optional[str], typer.Option("--benchmark-run", "-r")
    ] = None,
    task_id: Annotated[Optional[str], typer.Option("--task")] = None,
    agent_name: Annotated[Optional[str], typer.Option("--agent")] = None,
    code_execution_environment: Annotated[Optional[str], typer.Option("--env")] = None,
    min_score: Annotated[Optional[float], typer.Option("--min-score")] = None,
    filter: Annotated[Optional[str], typer.Option("--filter", "-f")] = None,
    limit: Annotated[Optional[int], typer.Option("--limit", "-n")] = None,
    split: Annotated[str, typer.Option("--split")] = "train",
    sample: Annotated[Optional[int], typer.Option("--sample")] = None,
    seed: Annotated[Optional[int], typer.Option("--seed")] = None,
    out_run_id: Annotated[Optional[str], typer.Option("--out-run-id")] = None,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Select executions and create a manifest."""
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.executions.query(
            benchmark_run_id=benchmark_run_id,
            task_id=task_id,
            agent_name=agent_name,
            code_execution_environment=code_execution_environment,
            min_score=min_score,
            filter=filter,
            limit=limit,
        )

        if not results:
            typer.echo("No results found matching criteria", err=True)
            raise typer.Exit(1)

        if sample and len(results) > sample:
            if seed is not None:
                random.seed(seed)
            results = random.sample(results, sample)

        # Convert results to manifest entries
        entries = create_entries_from_executions(results)

        query_parts = []
        if benchmark_run_id:
            query_parts.append(f"benchmark_run_id={benchmark_run_id}")
        if min_score:
            query_parts.append(f"min_score={min_score}")
        if filter:
            query_parts.append(f"filter={filter}")
        query_desc = " AND ".join(query_parts) if query_parts else "all executions"

        manifest = Manifest.create(
            entries=entries,
            run_id=out_run_id,
            query=query_desc,
            sample_size=sample,
            seed=seed,
            dataset=dataset,
            split=split,
            metadata={
                "selector": "executions",
                "total_results": len(results),
                "query_params": {
                    "benchmark_run_id": benchmark_run_id,
                    "task_id": task_id,
                    "agent_name": agent_name,
                    "code_execution_environment": code_execution_environment,
                    "min_score": min_score,
                    "filter": filter,
                    "limit": limit,
                },
            },
        )

        # Save manifest to default location
        manifest_path = (
            f"ocean://staging/{dataset}/{split}/manifests/{manifest.run_id}.jsonl"
        )
        manifest.save(manifest_path)

        typer.echo("\n📦 Manifest Created Successfully!")
        typer.echo(f"   URI: {manifest_path}")
        typer.echo(f"   Dataset: {dataset}")
        typer.echo(f"   Split: {split}")
        typer.echo(f"   Entries: {len(results):,}")
        typer.echo(f"   Run ID: {manifest.run_id}")
        if sample:
            typer.echo(f"   Sampled: {sample} from original query")
        typer.echo("\n💡 Next steps:")
        typer.echo(
            f"   View details: ocean list manifest-details {manifest.run_id} --dataset {dataset}"
        )
        typer.echo(
            f"   Process data: ocean process submit --manifest {manifest_path} --script <your_script.py>"
        )


@app.command("tasks")
def tasks(
    dataset: Annotated[str, typer.Option("--dataset", help="Dataset name")],
    task_id: Annotated[Optional[str], typer.Option("--task")] = None,
    source: Annotated[Optional[str], typer.Option("--source")] = None,
    split: Annotated[str, typer.Option("--split")] = "train",
    filter: Annotated[Optional[str], typer.Option("--filter", "-f")] = None,
    limit: Annotated[Optional[int], typer.Option("--limit", "-n")] = None,
    sample: Annotated[Optional[int], typer.Option("--sample")] = None,
    seed: Annotated[Optional[int], typer.Option("--seed")] = None,
    out_run_id: Annotated[Optional[str], typer.Option("--out-run-id")] = None,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Select tasks and create a manifest."""
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.tasks.query(
            task_id=task_id,
            source=source,
            split=split,
            filter=filter,
            limit=limit,
        )

        if not results:
            typer.echo("No results found matching criteria", err=True)
            raise typer.Exit(1)

        if sample and len(results) > sample:
            if seed is not None:
                random.seed(seed)
            results = random.sample(results, sample)

        # Convert results to manifest entries
        entries = create_entries_from_tasks(results)

        query_parts = []
        if task_id:
            query_parts.append(f"task_id={task_id}")
        if source:
            query_parts.append(f"source={source}")
        if filter:
            query_parts.append(f"filter={filter}")
        query_desc = " AND ".join(query_parts) if query_parts else "all tasks"

        manifest = Manifest.create(
            entries=entries,
            run_id=out_run_id,
            query=query_desc,
            sample_size=sample,
            seed=seed,
            dataset=dataset,
            split=split,
            metadata={
                "selector": "tasks",
                "total_results": len(results),
                "query_params": {
                    "task_id": task_id,
                    "source": source,
                    "split": split,
                    "filter": filter,
                    "limit": limit,
                },
            },
        )

        # Save manifest to default location
        manifest_path = (
            f"ocean://staging/{dataset}/{split}/manifests/{manifest.run_id}.jsonl"
        )
        manifest.save(manifest_path)

        typer.echo("\n📦 Manifest Created Successfully!")
        typer.echo(f"   URI: {manifest_path}")
        typer.echo(f"   Dataset: {dataset}")
        typer.echo(f"   Split: {split}")
        typer.echo(f"   Entries: {len(results):,}")
        typer.echo(f"   Run ID: {manifest.run_id}")
        if sample:
            typer.echo(f"   Sampled: {sample} from original query")
        typer.echo("\n💡 Next steps:")
        typer.echo(
            f"   View details: ocean list manifest-details {manifest.run_id} --dataset {dataset}"
        )
        typer.echo(
            f"   Process data: ocean process submit --manifest {manifest_path} --script <your_script.py>"
        )


@app.command("raw")
def raw(
    query: Annotated[str, typer.Argument(help="SQL query to execute")],
    dataset: Annotated[str, typer.Option("--dataset", help="Dataset name")],
    split: Annotated[str, typer.Option("--split")] = "train",
    sample: Annotated[Optional[int], typer.Option("--sample")] = None,
    seed: Annotated[Optional[int], typer.Option("--seed")] = None,
    out_run_id: Annotated[Optional[str], typer.Option("--out-run-id")] = None,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Select data using raw SQL query and create a manifest.

    Examples:
        ocean select raw "SELECT * FROM traces WHERE benchmark_run_id = 'abc123'" --dataset my-data
        ocean select raw "SELECT * FROM tasks WHERE split = 'train'" --dataset my-data --sample 100
    """
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.db.execute(query)

        if not results:
            typer.echo("No results found", err=True)
            raise typer.Exit(1)

        if sample and len(results) > sample:
            if seed is not None:
                random.seed(seed)
            results = random.sample(results, sample)

        # Convert results to manifest entries
        entries = create_entries_from_raw(results)

        manifest = Manifest.create(
            entries=entries,
            run_id=out_run_id,
            query=query,
            sample_size=sample,
            seed=seed,
            dataset=dataset,
            split=split,
            metadata={
                "selector": "raw",
                "total_results": len(results),
                "query_params": {
                    "raw_query": query,
                },
            },
        )

        # Save manifest to default location
        manifest_path = (
            f"ocean://staging/{dataset}/{split}/manifests/{manifest.run_id}.jsonl"
        )
        manifest.save(manifest_path)

        typer.echo("\n📦 Manifest Created Successfully!")
        typer.echo(f"   URI: {manifest_path}")
        typer.echo(f"   Dataset: {dataset}")
        typer.echo(f"   Split: {split}")
        typer.echo(f"   Entries: {len(results):,}")
        typer.echo(f"   Run ID: {manifest.run_id}")
        if sample:
            typer.echo(f"   Sampled: {sample} from original query")
        typer.echo("\n💡 Next steps:")
        typer.echo(
            f"   View details: ocean list manifest-details {manifest.run_id} --dataset {dataset}"
        )
        typer.echo(
            f"   Process data: ocean process submit --manifest {manifest_path} --script <your_script.py>"
        )


@app.command("verifications")
def verifications(
    dataset: Annotated[str, typer.Option("--dataset", help="Dataset name")],
    trace_id: Annotated[Optional[str], typer.Option("--trace")] = None,
    task_id: Annotated[Optional[str], typer.Option("--task")] = None,
    benchmark_run_id: Annotated[
        Optional[str], typer.Option("--benchmark-run", "-r")
    ] = None,
    min_score: Annotated[Optional[float], typer.Option("--min-score")] = None,
    filter: Annotated[Optional[str], typer.Option("--filter", "-f")] = None,
    limit: Annotated[Optional[int], typer.Option("--limit", "-n")] = None,
    split: Annotated[str, typer.Option("--split")] = "train",
    sample: Annotated[Optional[int], typer.Option("--sample")] = None,
    seed: Annotated[Optional[int], typer.Option("--seed")] = None,
    out_run_id: Annotated[Optional[str], typer.Option("--out-run-id")] = None,
    profile: ProfileOption = None,
    config: ConfigOption = None,
):
    """Select verifications and create a manifest."""
    with Ocean(profile=profile, config_path=config) as ocean:
        results = ocean.verifications.query(
            trace_id=trace_id,
            task_id=task_id,
            benchmark_run_id=benchmark_run_id,
            min_score=min_score,
            filter=filter,
            limit=limit,
        )

        if not results:
            typer.echo("No results found matching criteria", err=True)
            raise typer.Exit(1)

        if sample and len(results) > sample:
            if seed is not None:
                random.seed(seed)
            results = random.sample(results, sample)

        # Convert results to manifest entries
        entries = create_entries_from_verifications(results)

        query_parts = []
        if benchmark_run_id:
            query_parts.append(f"benchmark_run_id={benchmark_run_id}")
        if min_score:
            query_parts.append(f"min_score={min_score}")
        if filter:
            query_parts.append(f"filter={filter}")
        query_desc = " AND ".join(query_parts) if query_parts else "all verifications"

        manifest = Manifest.create(
            entries=entries,
            run_id=out_run_id,
            query=query_desc,
            sample_size=sample,
            seed=seed,
            dataset=dataset,
            split=split,
            metadata={
                "selector": "verifications",
                "total_results": len(results),
                "query_params": {
                    "trace_id": trace_id,
                    "task_id": task_id,
                    "benchmark_run_id": benchmark_run_id,
                    "min_score": min_score,
                    "filter": filter,
                    "limit": limit,
                },
            },
        )

        # Save manifest to default location
        manifest_path = (
            f"ocean://staging/{dataset}/{split}/manifests/{manifest.run_id}.jsonl"
        )
        manifest.save(manifest_path)

        typer.echo("\n📦 Manifest Created Successfully!")
        typer.echo(f"   URI: {manifest_path}")
        typer.echo(f"   Dataset: {dataset}")
        typer.echo(f"   Split: {split}")
        typer.echo(f"   Entries: {len(results):,}")
        typer.echo(f"   Run ID: {manifest.run_id}")
        if sample:
            typer.echo(f"   Sampled: {sample} from original query")
        typer.echo("\n💡 Next steps:")
        typer.echo(
            f"   View details: ocean list manifest-details {manifest.run_id} --dataset {dataset}"
        )
        typer.echo(
            f"   Process data: ocean process submit --manifest {manifest_path} --script <your_script.py>"
        )
