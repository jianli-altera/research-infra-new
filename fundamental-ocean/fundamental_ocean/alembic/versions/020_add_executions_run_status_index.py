"""add composite index on executions(benchmark_run_id, status)

This migration adds a composite index to optimize the batch execution summary
query used by the benchmark runs list endpoint. The query aggregates execution
counts grouped by benchmark_run_id and status:

    SELECT benchmark_run_id, status, COUNT(*) as count
    FROM executions
    WHERE benchmark_run_id = ANY(%(run_ids)s)
      AND status IS NOT NULL
    GROUP BY benchmark_run_id, status

The composite index allows PostgreSQL to:
1. Quickly filter by benchmark_run_id using index scan
2. Efficiently group by status without additional sorting
3. Use index-only scans when possible

Note: This uses regular CREATE INDEX (not CONCURRENTLY) because alembic runs
migrations inside a transaction. For production deployments with large tables,
consider running the index creation manually with CONCURRENTLY outside of alembic.

Revision ID: 020
Revises: 019
Create Date: 2025-11-26 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "020"
down_revision: Union[str, None] = "019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add composite index on executions(benchmark_run_id, status)."""

    print("Creating composite index idx_executions_run_status...")
    # Note: Using regular CREATE INDEX instead of CONCURRENTLY because
    # alembic runs inside a transaction. For large production tables,
    # consider running this manually with CONCURRENTLY outside of alembic.
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_executions_run_status
        ON executions(benchmark_run_id, status)
        WHERE benchmark_run_id IS NOT NULL AND status IS NOT NULL
    """)

    print(
        "Created composite index idx_executions_run_status on "
        "executions(benchmark_run_id, status) for efficient batch status aggregation"
    )


def downgrade() -> None:
    """Remove composite index on executions(benchmark_run_id, status)."""

    print("Dropping index idx_executions_run_status...")
    op.execute("""
        DROP INDEX IF EXISTS idx_executions_run_status
    """)

    print("Dropped index idx_executions_run_status")
