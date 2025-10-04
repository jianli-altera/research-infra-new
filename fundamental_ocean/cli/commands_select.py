"""Select commands for creating manifests."""

import random
from typing import Optional
import typer
from typing_extensions import Annotated

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.cli.types import ProfileOption, ConfigOption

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
    out: Annotated[Optional[str], typer.Option("--out")] = None,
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

        query_parts = []
        if benchmark_run_id:
            query_parts.append(f"benchmark_run_id={benchmark_run_id}")
        if min_score:
            query_parts.append(f"min_score={min_score}")
        if filter:
            query_parts.append(f"filter={filter}")
        query_desc = " AND ".join(query_parts) if query_parts else "all executions"

        manifest = Manifest.create(
            entries=[],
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

        manifest_path = manifest.save(out) if out else manifest.save()

        typer.echo(f"\n✓ Created manifest: {manifest_path}")
        typer.echo(f"  Dataset: {dataset} ({split})")
        typer.echo(f"  Entries: {len(results)}")
        typer.echo(f"  Run ID: {manifest.run_id}")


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
    out: Annotated[Optional[str], typer.Option("--out")] = None,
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

        query_parts = []
        if task_id:
            query_parts.append(f"task_id={task_id}")
        if source:
            query_parts.append(f"source={source}")
        if filter:
            query_parts.append(f"filter={filter}")
        query_desc = " AND ".join(query_parts) if query_parts else "all tasks"

        manifest = Manifest.create(
            entries=[],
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

        manifest_path = manifest.save(out) if out else manifest.save()

        typer.echo(f"\n✓ Created manifest: {manifest_path}")
        typer.echo(f"  Dataset: {dataset} ({split})")
        typer.echo(f"  Entries: {len(results)}")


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
    out: Annotated[Optional[str], typer.Option("--out")] = None,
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

        query_parts = []
        if benchmark_run_id:
            query_parts.append(f"benchmark_run_id={benchmark_run_id}")
        if min_score:
            query_parts.append(f"min_score={min_score}")
        if filter:
            query_parts.append(f"filter={filter}")
        query_desc = " AND ".join(query_parts) if query_parts else "all verifications"

        manifest = Manifest.create(
            entries=[],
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

        manifest_path = manifest.save(out) if out else manifest.save()

        typer.echo(f"\n✓ Created manifest: {manifest_path}")
        typer.echo(f"  Dataset: {dataset} ({split})")
        typer.echo(f"  Entries: {len(results)}")
