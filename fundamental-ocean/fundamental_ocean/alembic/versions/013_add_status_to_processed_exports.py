"""add status field to processed_exports table

This adds a status field to track export processing state:
- 'processing': Export is currently being processed
- 'completed': Export was successfully processed
- 'failed': Export processing failed

This prevents race conditions where the poller spawns multiple processors
for the same export before the first one finishes.

Revision ID: 013
Revises: 012
Create Date: 2025-10-30 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "013"
down_revision: Union[str, None] = "012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add status field to processed_exports table."""

    # Add status column (default to 'completed' for existing rows)
    op.execute("""
        ALTER TABLE processed_exports
        ADD COLUMN IF NOT EXISTS status VARCHAR(20) DEFAULT 'completed';
    """)

    # Add check constraint to ensure valid status values
    op.execute("""
        ALTER TABLE processed_exports
        ADD CONSTRAINT check_status_valid
        CHECK (status IN ('processing', 'completed', 'failed'));
    """)

    # Add index for querying by status
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_processed_exports_status
        ON processed_exports(status);
    """)

    # Add composite index for project + status queries
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_processed_exports_project_status
        ON processed_exports(project, status);
    """)

    print(
        "✅ Added status field to processed_exports table:\n"
        "   - status VARCHAR(20) with check constraint (processing|completed|failed)\n"
        "   - idx_processed_exports_status\n"
        "   - idx_processed_exports_project_status\n"
        "   - Existing rows defaulted to 'completed'"
    )


def downgrade() -> None:
    """Remove status field from processed_exports table."""

    op.execute("""
        DROP INDEX IF EXISTS idx_processed_exports_project_status;
    """)

    op.execute("""
        DROP INDEX IF EXISTS idx_processed_exports_status;
    """)

    op.execute("""
        ALTER TABLE processed_exports
        DROP CONSTRAINT IF EXISTS check_status_valid;
    """)

    op.execute("""
        ALTER TABLE processed_exports
        DROP COLUMN IF EXISTS status;
    """)

    print("✅ Removed status field from processed_exports table")
