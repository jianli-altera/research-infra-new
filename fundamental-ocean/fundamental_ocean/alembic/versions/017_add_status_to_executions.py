"""add status and status_reason to executions

Adds status tracking columns to the executions table:
- status: ENUM column for execution lifecycle states
- status_reason: TEXT column for human-readable failure explanations

The status column uses PostgreSQL ENUM type with values matching ExecutionStatus:
- not_started
- agent_running
- verifying
- analysing
- completed
- agent_failed
- verification_failed
- analysis_failed
- cancelled

Columns are added as nullable with no default to avoid backfill.
Backfill will be done in a subsequent migration after dual-write logic is in place.

Revision ID: 017
Revises: 016
Create Date: 2025-10-31 11:45:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "017"
down_revision: Union[str, None] = "016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add status and status_reason columns to executions table."""

    # Step 1: Create ENUM type for execution status
    print("Creating execution_status_enum type...")
    op.execute("""
        CREATE TYPE execution_status_enum AS ENUM (
            'not_started',
            'agent_running',
            'verifying',
            'analysing',
            'completed',
            'agent_failed',
            'verification_failed',
            'analysis_failed',
            'cancelled'
        );
    """)

    # Step 2: Add status column (nullable, no default, no backfill)
    print("Adding status column to executions table...")
    op.execute("""
        ALTER TABLE executions
        ADD COLUMN status execution_status_enum;
    """)

    # Step 3: Add status_reason column (nullable, for failure explanations)
    print("Adding status_reason column to executions table...")
    op.execute("""
        ALTER TABLE executions
        ADD COLUMN status_reason TEXT;
    """)

    print(
        "✅ Added status columns to executions table:\n"
        "   - status: execution_status_enum (nullable, no default)\n"
        "   - status_reason: TEXT (nullable)\n"
        "   Note: Backfill will be done in a subsequent migration"
    )


def downgrade() -> None:
    """Remove status and status_reason columns from executions table."""

    print("Removing status and status_reason columns...")
    op.execute("""
        ALTER TABLE executions
        DROP COLUMN IF EXISTS status;
    """)

    op.execute("""
        ALTER TABLE executions
        DROP COLUMN IF EXISTS status_reason;
    """)

    print("Dropping execution_status_enum type...")
    op.execute("""
        DROP TYPE IF EXISTS execution_status_enum;
    """)

    print("✅ Removed status columns and ENUM type from executions table")
