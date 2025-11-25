"""add status column for soft delete functionality

This migration adds soft delete support with:
1. status ENUM ('ACTIVE', 'INACTIVE') for explicit state
2. Optimized partial indexes for both active and inactive query patterns

Revision ID: 015
Revises: 014
Create Date: 2025-10-31 08:58:00.000000

"""

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "015"
down_revision: Union[str, None] = "014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add status column for soft delete with optimized indexes."""

    # Create ENUM type for status
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE status AS ENUM ('ACTIVE', 'INACTIVE');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)

    # Add status column with default 'ACTIVE'
    op.execute("""
        ALTER TABLE benchmark_test_cases
        ADD COLUMN IF NOT EXISTS status status NOT NULL DEFAULT 'ACTIVE'
    """)

    # Verify no NULL status values
    conn = op.get_bind()
    result = conn.execute(
        text("SELECT COUNT(*) FROM benchmark_test_cases WHERE status IS NULL")
    )
    null_status_count = result.fetchone()[0]

    if null_status_count > 0:
        raise Exception(
            f"Data integrity check failed: {null_status_count} rows have NULL status"
        )

    # Create partial indexes for active and inactive task queries
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_benchmark_test_cases_active_tasks
        ON benchmark_test_cases(created_at DESC)
        WHERE status = 'ACTIVE'
    """)

    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_benchmark_test_cases_inactive_tasks
        ON benchmark_test_cases(created_at DESC)
        WHERE status = 'INACTIVE'
    """)

    # Print status distribution
    result = conn.execute(
        text("""
        SELECT status, COUNT(*) as count
        FROM benchmark_test_cases
        GROUP BY status
    """)
    )

    print("=" * 80)
    print("✅ Soft delete column added successfully!")
    print("   Column: status status NOT NULL DEFAULT 'ACTIVE'")
    print("   Indexes: idx_benchmark_test_cases_active_tasks (partial)")
    print("            idx_benchmark_test_cases_inactive_tasks (partial)")
    print("\n   Current status distribution:")
    for row in result:
        print(f"     {row[0]}: {row[1]} tasks")
    print("=" * 80)


def downgrade() -> None:
    """Remove soft delete column and indexes."""

    op.execute("DROP INDEX IF EXISTS idx_benchmark_test_cases_inactive_tasks")
    op.execute("DROP INDEX IF EXISTS idx_benchmark_test_cases_active_tasks")
    op.execute("ALTER TABLE benchmark_test_cases DROP COLUMN IF EXISTS status")
    op.execute("DROP TYPE IF EXISTS status")

    print("=" * 80)
    print("✅ Rolled back soft delete implementation")
    print("⚠️  WARNING: Any soft delete data has been permanently lost")
    print("=" * 80)
