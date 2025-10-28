"""add metadata username index to ocean_benchmark_runs

Adds an expression index on (metadata->>'username') to optimize the get_distinct_creators
query. This improves performance when filtering benchmark runs by creator in the UI.

The index allows efficient lookups of benchmark runs by creator username stored in the
metadata JSONB column, particularly for the creators filter in the tree view.

Revision ID: 007
Revises: 006
Create Date: 2025-01-28 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "007"
down_revision: Union[str, None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add expression index on metadata->>'username' for efficient creator filtering."""

    # Create expression index on metadata->>'username'
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_ocean_benchmark_runs_metadata_username
        ON ocean_benchmark_runs ((metadata->>'username'));
    """)

    print(
        "✅ Added expression index idx_ocean_benchmark_runs_metadata_username to ocean_benchmark_runs table"
    )


def downgrade() -> None:
    """Remove metadata->>'username' expression index."""

    # Drop the expression index
    op.execute("""
        DROP INDEX IF EXISTS idx_ocean_benchmark_runs_metadata_username;
    """)

    print(
        "✅ Removed expression index idx_ocean_benchmark_runs_metadata_username from ocean_benchmark_runs table"
    )
