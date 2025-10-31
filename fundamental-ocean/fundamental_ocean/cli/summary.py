"""Summary statistics for CLI output."""

import sys
from datetime import datetime
from typing import Any, Dict, List, Union

from fundamental_ocean.models import (
    BenchmarkExecutionResponse,
    ExecutionAnalysisResponse,
    TaskResponse,
    UserExecutionResponse,
    VerificationResultResponse,
)


def print_execution_summary(
    results: List[Union[BenchmarkExecutionResponse, UserExecutionResponse]],
    filters: Dict[str, Any],
) -> None:
    """Print summary statistics for execution query results.

    Args:
        results: List of BenchmarkExecutionResponse or UserExecutionResponse objects
        filters: Dictionary of applied filters
    """
    if not results:
        print("\n📊 Query Summary:", file=sys.stderr)
        print("   Results: 0", file=sys.stderr)
        print(
            f"   Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr
        )
        print("", file=sys.stderr)
        return

    print("\n📊 Query Summary:", file=sys.stderr)
    print(f"   Results: {len(results)}", file=sys.stderr)

    # Show applied filters
    filter_strs = []
    if filters.get("benchmark_run_id"):
        filter_strs.append(f"benchmark_run_id={filters['benchmark_run_id']}")
    if filters.get("task_id"):
        filter_strs.append(f"task_id={filters['task_id']}")
    if filters.get("agent_name"):
        filter_strs.append(f"agent={filters['agent_name']}")
    if filters.get("code_execution_environment"):
        filter_strs.append(f"env={filters['code_execution_environment']}")
    if filters.get("min_score"):
        filter_strs.append(f"min_score>={filters['min_score']}")
    if filters.get("filter"):
        filter_strs.append(f"filter={filters['filter']}")

    if filter_strs:
        print(f"   Filters: {', '.join(filter_strs)}", file=sys.stderr)

    # Separate benchmark and user executions
    benchmark_executions = [
        r for r in results if isinstance(r, BenchmarkExecutionResponse)
    ]
    user_executions = [r for r in results if isinstance(r, UserExecutionResponse)]

    # Source breakdown
    if benchmark_executions and user_executions:
        print(
            f"   Sources: benchmark={len(benchmark_executions)}, user={len(user_executions)}",
            file=sys.stderr,
        )
    elif benchmark_executions:
        print("   Source: benchmark", file=sys.stderr)
    elif user_executions:
        print("   Source: user", file=sys.stderr)

    # Verification score statistics (only for benchmark executions)
    benchmark_scores = [
        r.avg_verification_score
        for r in benchmark_executions
        if r.avg_verification_score is not None
    ]
    if benchmark_scores:
        avg_score = sum(benchmark_scores) / len(benchmark_scores)
        min_score = min(benchmark_scores)
        max_score = max(benchmark_scores)
        print(
            f"   Avg verification score: {avg_score:.2f} (range: {min_score:.2f}-{max_score:.2f})",
            file=sys.stderr,
        )

    # Duration statistics
    durations = [r.duration_ms for r in results if r.duration_ms is not None]
    if durations:
        avg_duration = sum(durations) / len(durations)
        min_duration = min(durations)
        max_duration = max(durations)
        print(
            f"   Avg duration: {avg_duration / 1000:.1f}s (range: {min_duration / 1000:.1f}s-{max_duration / 1000:.1f}s)",
            file=sys.stderr,
        )

    # Agent breakdown
    agents = {}
    for r in results:
        if r.agent_traces and r.agent_traces[0].agent_name:
            agent = r.agent_traces[0].agent_name
            agents[agent] = agents.get(agent, 0) + 1
        else:
            agents["unknown"] = agents.get("unknown", 0) + 1

    if len(agents) > 1:
        print(
            f"   Agents: {', '.join(f'{k}={v}' for k, v in agents.items())}",
            file=sys.stderr,
        )

    # Code execution environment breakdown
    environments = {}
    for r in results:
        env = r.code_execution_environment or "unknown"
        environments[env] = environments.get(env, 0) + 1

    if len(environments) > 1:
        print(
            f"   Environments: {', '.join(f'{k}={v}' for k, v in environments.items())}",
            file=sys.stderr,
        )

    # Benchmark run breakdown (for benchmark executions)
    if benchmark_executions:
        benchmark_runs = {}
        for r in benchmark_executions:
            run_id = r.benchmark_run_id or "unknown"
            benchmark_runs[run_id] = benchmark_runs.get(run_id, 0) + 1

        if len(benchmark_runs) > 1:
            print(
                f"   Benchmark runs: {', '.join(f'{k}={v}' for k, v in benchmark_runs.items())}",
                file=sys.stderr,
            )

    # Verification count statistics (for benchmark executions)
    verification_counts = [
        r.verification_count
        for r in benchmark_executions
        if r.verification_count is not None
    ]
    if verification_counts:
        avg_verifications = sum(verification_counts) / len(verification_counts)
        min_verifications = min(verification_counts)
        max_verifications = max(verification_counts)
        print(
            f"   Avg verifications per execution: {avg_verifications:.1f} (range: {min_verifications}-{max_verifications})",
            file=sys.stderr,
        )

    print(f"   Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr)
    print("", file=sys.stderr)


def print_task_summary(results: List[TaskResponse], filters: Dict[str, Any]) -> None:
    """Print summary statistics for task query results.

    Args:
        results: List of TaskResponse objects
        filters: Dictionary of applied filters
    """
    if not results:
        print("\n📊 Query Summary:", file=sys.stderr)
        print("   Results: 0", file=sys.stderr)
        print(
            f"   Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr
        )
        print("", file=sys.stderr)
        return

    print("\n📊 Query Summary:", file=sys.stderr)
    print(f"   Results: {len(results)}", file=sys.stderr)

    # Show applied filters
    filter_strs = []
    if filters.get("task_id"):
        filter_strs.append(f"task_id={filters['task_id']}")
    if filters.get("source"):
        filter_strs.append(f"source={filters['source']}")
    if filters.get("split"):
        filter_strs.append(f"split={filters['split']}")
    if filters.get("filter"):
        filter_strs.append(f"filter={filters['filter']}")

    if filter_strs:
        print(f"   Filters: {', '.join(filter_strs)}", file=sys.stderr)

    # Source breakdown
    sources = {}
    splits = {}
    tags_count = {}

    for task in results:
        # Count sources
        source = task.source or "unknown"
        sources[source] = sources.get(source, 0) + 1

        # Count splits
        split = task.split or "unknown"
        splits[split] = splits.get(split, 0) + 1

        # Count tags
        if task.tags:
            for tag in task.tags:
                tags_count[tag] = tags_count.get(tag, 0) + 1

    # Display source breakdown
    if sources:
        print(
            f"   Sources: {', '.join(f'{k}={v}' for k, v in sources.items())}",
            file=sys.stderr,
        )

    # Display split breakdown
    if splits and len(splits) > 1:
        print(
            f"   Splits: {', '.join(f'{k}={v}' for k, v in splits.items())}",
            file=sys.stderr,
        )

    # Display top tags
    if tags_count:
        sorted_tags = sorted(tags_count.items(), key=lambda x: x[1], reverse=True)
        top_tags = sorted_tags[:5]  # Show top 5 tags
        print(
            f"   Top tags: {', '.join(f'{k}={v}' for k, v in top_tags)}",
            file=sys.stderr,
        )

    # Display task ID range if available
    task_ids = [task.task_id for task in results if task.task_id]
    if task_ids:
        try:
            # Try to extract numeric parts for range calculation
            numeric_ids = []
            for task_id in task_ids:
                if task_id and task_id.startswith("Task_"):
                    try:
                        numeric_part = int(task_id.split("_")[1])
                        numeric_ids.append(numeric_part)
                    except (ValueError, IndexError):
                        pass

            if numeric_ids:
                min_id = min(numeric_ids)
                max_id = max(numeric_ids)
                if min_id == max_id:
                    print(f"   Task ID: Task_{min_id}", file=sys.stderr)
                else:
                    print(
                        f"   Task ID range: Task_{min_id} - Task_{max_id}",
                        file=sys.stderr,
                    )
        except Exception:
            # If parsing fails, just show count
            pass

    # Display creation date range
    creation_dates = [task.created_at for task in results if task.created_at]
    if creation_dates:
        try:
            parsed_dates = [
                datetime.fromisoformat(date.replace("Z", "+00:00"))
                for date in creation_dates
            ]
            min_date = min(parsed_dates)
            max_date = max(parsed_dates)
            if min_date.date() == max_date.date():
                print(f"   Created: {min_date.strftime('%Y-%m-%d')}", file=sys.stderr)
            else:
                print(
                    f"   Created: {min_date.strftime('%Y-%m-%d')} - {max_date.strftime('%Y-%m-%d')}",
                    file=sys.stderr,
                )
        except Exception:
            # If date parsing fails, skip this section
            pass

    print(f"   Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr)
    print("", file=sys.stderr)


def print_analysis_summary(
    results: List[ExecutionAnalysisResponse], filters: Dict[str, Any]
) -> None:
    """Print summary statistics for execution analysis query results.

    Args:
        results: List of ExecutionAnalysisResponse objects
        filters: Dictionary of applied filters
    """
    if not results:
        print("\n📊 Query Summary:", file=sys.stderr)
        print("   Results: 0", file=sys.stderr)
        print(
            f"   Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr
        )
        print("", file=sys.stderr)
        return


def print_verification_summary(
    results: List[VerificationResultResponse], filters: Dict[str, Any]
) -> None:
    """Print summary statistics for verification query results.

    Args:
        results: List of VerificationResultResponse objects
        filters: Dictionary of applied filters
    """
    if not results:
        print("\n📊 Query Summary:", file=sys.stderr)
        print("   Results: 0", file=sys.stderr)
        print(
            f"   Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr
        )
        print("", file=sys.stderr)
        return

    print("\n📊 Query Summary:", file=sys.stderr)
    print(f"   Results: {len(results)}", file=sys.stderr)

    # Show applied filters
    filter_strs = []
    if filters.get("trace_id"):
        filter_strs.append(f"trace_id={filters['trace_id']}")
    if filters.get("task_id"):
        filter_strs.append(f"task_id={filters['task_id']}")
    if filters.get("benchmark_run_id"):
        filter_strs.append(f"benchmark_run_id={filters['benchmark_run_id']}")
    if filters.get("min_score"):
        filter_strs.append(f"min_score>={filters['min_score']}")
    if filters.get("filter"):
        filter_strs.append(f"filter={filters['filter']}")

    if filter_strs:
        print(f"   Filters: {', '.join(filter_strs)}", file=sys.stderr)

    # Score statistics
    scores = [v.score for v in results if v.score is not None]
    if scores:
        avg_score = sum(scores) / len(scores)
        min_score = min(scores)
        max_score = max(scores)
        print(
            f"   Avg score: {avg_score:.2f} (range: {min_score:.2f}-{max_score:.2f})",
            file=sys.stderr,
        )
    else:
        print("   No scores available", file=sys.stderr)

    # Verification type breakdown
    types = {}
    for v in results:
        v_type = v.type or "unknown"
        types[v_type] = types.get(v_type, 0) + 1

    if types:
        print(
            f"   Types: {', '.join(f'{k}={v}' for k, v in types.items())}",
            file=sys.stderr,
        )

    # Benchmark run breakdown
    benchmark_runs = {}
    for v in results:
        run_id = v.benchmark_run_id or "unknown"
        benchmark_runs[run_id] = benchmark_runs.get(run_id, 0) + 1

    if len(benchmark_runs) > 1:
        print(
            f"   Benchmark runs: {', '.join(f'{k}={v}' for k, v in benchmark_runs.items())}",
            file=sys.stderr,
        )

    # Task ID breakdown
    task_ids = {}
    for v in results:
        task_id = v.task_id or "unknown"
        task_ids[task_id] = task_ids.get(task_id, 0) + 1

    if len(task_ids) > 1 and len(task_ids) <= 10:  # Only show if not too many
        print(
            f"   Tasks: {', '.join(f'{k}={v}' for k, v in task_ids.items())}",
            file=sys.stderr,
        )

    # Duration statistics
    durations = [v.duration_ms for v in results if v.duration_ms is not None]
    if durations:
        avg_duration = sum(durations) / len(durations)
        min_duration = min(durations)
        max_duration = max(durations)
        print(
            f"   Avg duration: {avg_duration / 1000:.1f}s (range: {min_duration / 1000:.1f}s-{max_duration / 1000:.1f}s)",
            file=sys.stderr,
        )

    # Verifier agent breakdown
    verifiers = {}
    for v in results:
        if v.verifier_trace and v.verifier_trace.agent_name:
            agent = v.verifier_trace.agent_name
            verifiers[agent] = verifiers.get(agent, 0) + 1

    if verifiers:
        print(
            f"   Verifiers: {', '.join(f'{k}={v}' for k, v in verifiers.items())}",
            file=sys.stderr,
        )

    # Score distribution
    if scores:
        high_scores = len([s for s in scores if s >= 8.0])
        medium_scores = len([s for s in scores if 5.0 <= s < 8.0])
        low_scores = len([s for s in scores if s < 5.0])

        total_scored = len(scores)
        if total_scored > 0:
            print(
                f"   Score distribution: High(≥8.0)={high_scores}, Medium(5.0-7.9)={medium_scores}, Low(<5.0)={low_scores}",
                file=sys.stderr,
            )

    print(f"   Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr)
    print("", file=sys.stderr)
