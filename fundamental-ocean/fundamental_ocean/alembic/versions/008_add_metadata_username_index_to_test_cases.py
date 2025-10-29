"""add metadata username index to benchmark_test_cases

Adds an expression index on (metadata->>'username') to optimize the get_distinct_creators
query for tasks. This improves performance when filtering tasks by creator in queries.

The index allows efficient lookups of tasks by creator username stored in the
metadata JSONB column, matching the pattern already used for benchmark_runs.

Revision ID: 008
Revises: 007
Create Date: 2025-01-28 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "008"
down_revision: Union[str, None] = "007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add expression index on metadata->>'username' for efficient creator filtering."""

    # Create expression index on metadata->>'username'
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_benchmark_test_cases_metadata_username
        ON benchmark_test_cases ((metadata->>'username'));
    """)

    print(
        "✅ Added expression index idx_benchmark_test_cases_metadata_username to benchmark_test_cases table"
    )


def downgrade() -> None:
    """Remove metadata->>'username' expression index."""

    # Drop the expression index
    op.execute("""
        DROP INDEX IF EXISTS idx_benchmark_test_cases_metadata_username;
    """)

    print(
        "✅ Removed expression index idx_benchmark_test_cases_metadata_username from benchmark_test_cases table"
    )
