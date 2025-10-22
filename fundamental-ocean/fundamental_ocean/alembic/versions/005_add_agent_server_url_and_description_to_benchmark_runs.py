"""add agent_server_url and description to ocean_benchmark_runs, drop benchmark_type

Adds agent_server_url and description columns to ocean_benchmark_runs table to support
new benchmark run API structure, and removes benchmark_type column:
- agent_server_url (TEXT) - URL of the agent server
- description (TEXT) - User-provided description of the benchmark run
- Drops benchmark_type column (no longer needed)

Revision ID: 005
Revises: 004
Create Date: 2025-01-21 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add agent_server_url and description columns to ocean_benchmark_runs table and drop benchmark_type."""

    # Add agent_server_url column
    op.execute("""
        ALTER TABLE ocean_benchmark_runs
        ADD COLUMN IF NOT EXISTS agent_server_url TEXT;
    """)

    # Add description column
    op.execute("""
        ALTER TABLE ocean_benchmark_runs
        ADD COLUMN IF NOT EXISTS description TEXT;
    """)

    # Drop benchmark_type index and column
    op.execute("""
        DROP INDEX IF EXISTS idx_ocean_benchmark_runs_benchmark_type;
    """)

    op.execute("""
        ALTER TABLE ocean_benchmark_runs
        DROP COLUMN IF EXISTS benchmark_type;
    """)

    # Create index for agent_server_url for performance
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_ocean_benchmark_runs_agent_server_url 
        ON ocean_benchmark_runs(agent_server_url);
    """)

    print(
        "✅ Added agent_server_url and description columns and dropped benchmark_type from ocean_benchmark_runs table"
    )


def downgrade() -> None:
    """Remove agent_server_url and description columns from ocean_benchmark_runs table and restore benchmark_type."""

    # Drop index first
    op.execute("""
        DROP INDEX IF EXISTS idx_ocean_benchmark_runs_agent_server_url;
    """)

    # Drop columns
    op.execute("""
        ALTER TABLE ocean_benchmark_runs
        DROP COLUMN IF EXISTS agent_server_url;
    """)

    op.execute("""
        ALTER TABLE ocean_benchmark_runs
        DROP COLUMN IF EXISTS description;
    """)

    # Restore benchmark_type column and index
    op.execute("""
        ALTER TABLE ocean_benchmark_runs
        ADD COLUMN IF NOT EXISTS benchmark_type TEXT NOT NULL DEFAULT 'unknown';
    """)

    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_ocean_benchmark_runs_benchmark_type 
        ON ocean_benchmark_runs(benchmark_type);
    """)

    print(
        "✅ Removed agent_server_url and description columns and restored benchmark_type to ocean_benchmark_runs table"
    )
