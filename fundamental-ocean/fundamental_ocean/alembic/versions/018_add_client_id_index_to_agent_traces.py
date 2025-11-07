"""Add GIN index on client_id JSONB path in agent_traces

Revision ID: 018
Revises: 017
Create Date: 2025-11-06 00:00:00.000000

This migration adds a specialized index to dramatically speed up queries
that filter agent_traces by the client_id buried in the langgraph_trace JSONB.

Performance impact:
- Before: Full table scan (25+ minutes for large tables)
- After: Index lookup (milliseconds)
"""

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

# revision identifiers, used by Alembic.
revision: str = "018"
down_revision: Union[str, None] = "017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add btree index on client_id JSONB path for fast lookups.

    Note: We use a regular btree index (not CONCURRENTLY) because:
    1. CONCURRENTLY cannot run inside Alembic's transaction block
    2. For equality lookups (which this is), btree is efficient
    3. The index creation will lock the table briefly, but this is acceptable
       for a one-time migration
    """

    # Create a btree index on the specific JSONB path used in queries
    # This allows PostgreSQL to quickly find agent_traces by client_id
    # without scanning the entire table
    #
    # We use a functional index on the extracted text value for optimal
    # equality comparison performance
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_agent_traces_client_id
        ON agent_traces (
            (langgraph_trace->'runs'->0->'metadata'->>'client_id')
        )
    """)


def downgrade() -> None:
    """Remove the client_id index."""
    op.execute("DROP INDEX IF EXISTS idx_agent_traces_client_id")
