"""add execution_analysis table

Revision ID: 006
Revises: 005
Create Date: 2025-10-27 17:53:21.283698

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "006"
down_revision: Union[str, None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema - add execution_analysis table."""
    op.execute("""
        CREATE TABLE IF NOT EXISTS execution_analysis (
            id SERIAL PRIMARY KEY,
            benchmark_run_id TEXT NOT NULL,
            task_id TEXT,
            trace_ids JSONB,
            analysis TEXT NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)

    # Create non-unique index for query performance
    # Note: Changed from UNIQUE to allow multiple analyses for the same combination
    # The application handles duplicates via upsert() logic in analyses.py
    op.execute("""
        CREATE INDEX IF NOT EXISTS execution_analysis_lookup_idx
        ON execution_analysis (benchmark_run_id, COALESCE(task_id, ''), COALESCE(trace_ids::text, ''))
    """)


def downgrade() -> None:
    """Downgrade schema - drop execution_analysis table."""
    op.execute("DROP TABLE IF EXISTS execution_analysis")
