"""add verification_results score indexes for programmatic score aggregation

Adds indexes on verification_results table to optimize score aggregation queries
used by the v1 benchmark runs API. These indexes enable efficient computation of
average programmatic scores broken down by verification type.

The indexes support:
- Benchmark-level score aggregation (all tasks)
- Per-task score aggregation
- Filtering by verification type
- Filtering out invalid scores (< 0 or > 10, NULL)

Revision ID: 011
Revises: 010
Create Date: 2025-01-28 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "011"
down_revision: Union[str, None] = "010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add indexes for score aggregation queries."""

    # Index for benchmark-level score aggregation (used by list API)
    # Supports: GROUP BY benchmark_run_id, type with score filtering
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_verification_results_benchmark_scores
        ON verification_results(benchmark_run_id, type, score)
        WHERE score >= 0 AND score <= 10;
    """)

    # Index for task-level score aggregation (used by detail API)
    # Supports: GROUP BY benchmark_run_id, task_id, type with score filtering
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_verification_results_task_scores
        ON verification_results(benchmark_run_id, task_id, type, score)
        WHERE score >= 0 AND score <= 10;
    """)

    print(
        "✅ Added indexes for verification_results score aggregation:\n"
        "   - idx_verification_results_benchmark_scores (benchmark_run_id, type, score)\n"
        "   - idx_verification_results_task_scores (benchmark_run_id, task_id, type, score)"
    )


def downgrade() -> None:
    """Remove score aggregation indexes."""

    op.execute("""
        DROP INDEX IF EXISTS idx_verification_results_task_scores;
    """)

    op.execute("""
        DROP INDEX IF EXISTS idx_verification_results_benchmark_scores;
    """)

    print(
        "✅ Removed score aggregation indexes from verification_results table"
    )
