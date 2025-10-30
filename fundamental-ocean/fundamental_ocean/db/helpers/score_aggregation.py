"""Helper functions for building score aggregation queries."""

from typing import Tuple, List, Any


def build_benchmark_run_score_query(
    include_task_breakdown: bool = False,
) -> Tuple[str, str]:
    """Build SQL CTEs for score aggregation at benchmark run level.

    Args:
        include_task_breakdown: If True, returns both run-level and task-level CTEs

    Returns:
        Tuple of (cte_sql, select_columns_sql)
        - cte_sql: The WITH clauses for score aggregation
        - select_columns_sql: The columns to add to SELECT
    """

    # CTE for per-type statistics at benchmark run level
    run_level_cte = """
    verification_stats AS (
        SELECT
            benchmark_run_id,
            type as verification_type,
            ROUND(AVG(score)::numeric, 2) as avg_score,
            ROUND(MIN(score)::numeric, 2) as min_score,
            ROUND(MAX(score)::numeric, 2) as max_score,
            COUNT(*) as verification_count
        FROM verification_results
        WHERE score >= 0 AND score <= 10
        GROUP BY benchmark_run_id, type
    ),
    overall_stats AS (
        SELECT
            benchmark_run_id,
            ROUND(AVG(score)::numeric, 2) as overall_avg_score
        FROM verification_results
        WHERE score >= 0 AND score <= 10
        GROUP BY benchmark_run_id
    )
    """

    # Select columns for run-level scores
    select_columns = """
    os.overall_avg_score as avg_programmatic_score,
    jsonb_object_agg(
        vs.verification_type,
        jsonb_build_object(
            'avg', vs.avg_score,
            'min', vs.min_score,
            'max', vs.max_score,
            'count', vs.verification_count
        )
    ) FILTER (WHERE vs.verification_type IS NOT NULL) as score_stats_by_type
    """

    if include_task_breakdown:
        # Add task-level CTEs
        task_cte = """
    ,
    task_verification_stats AS (
        SELECT
            benchmark_run_id,
            task_id,
            type as verification_type,
            ROUND(AVG(score)::numeric, 2) as avg_score,
            ROUND(MIN(score)::numeric, 2) as min_score,
            ROUND(MAX(score)::numeric, 2) as max_score,
            COUNT(*) as verification_count
        FROM verification_results
        WHERE score >= 0 AND score <= 10
        GROUP BY benchmark_run_id, task_id, type
    ),
    task_overall_stats AS (
        SELECT
            benchmark_run_id,
            task_id,
            ROUND(AVG(score)::numeric, 2) as overall_avg_score
        FROM verification_results
        WHERE score >= 0 AND score <= 10
        GROUP BY benchmark_run_id, task_id
    )
        """
        run_level_cte += task_cte

    return run_level_cte, select_columns


def build_task_score_query(benchmark_run_id_param_index: int = 1) -> str:
    """Build SQL query to get per-task score breakdown for a specific benchmark run.

    Args:
        benchmark_run_id_param_index: The parameter index for benchmark_run_id (%s)

    Returns:
        Complete SQL query string
    """
    query = f"""
    WITH task_verification_stats AS (
        SELECT
            benchmark_run_id,
            task_id,
            type as verification_type,
            ROUND(AVG(score)::numeric, 2) as avg_score,
            ROUND(MIN(score)::numeric, 2) as min_score,
            ROUND(MAX(score)::numeric, 2) as max_score,
            COUNT(*) as verification_count
        FROM verification_results
        WHERE benchmark_run_id = %s
          AND score >= 0 AND score <= 10
        GROUP BY benchmark_run_id, task_id, type
    ),
    task_overall_stats AS (
        SELECT
            benchmark_run_id,
            task_id,
            ROUND(AVG(score)::numeric, 2) as overall_avg_score
        FROM verification_results
        WHERE benchmark_run_id = %s
          AND score >= 0 AND score <= 10
        GROUP BY benchmark_run_id, task_id
    )
    SELECT
        tos.task_id,
        tos.overall_avg_score as avg_programmatic_score,
        jsonb_object_agg(
            tvs.verification_type,
            jsonb_build_object(
                'avg', tvs.avg_score,
                'min', tvs.min_score,
                'max', tvs.max_score,
                'count', tvs.verification_count
            )
        ) FILTER (WHERE tvs.verification_type IS NOT NULL) as score_stats_by_type
    FROM task_overall_stats tos
    LEFT JOIN task_verification_stats tvs
        ON tos.task_id = tvs.task_id
        AND tos.benchmark_run_id = tvs.benchmark_run_id
    WHERE tos.benchmark_run_id = %s
    GROUP BY tos.task_id, tos.overall_avg_score
    """
    return query
