"""add uuid column and backfill existing test cases

RECOMMENDED 2-MIGRATION APPROACH: This is migration 1 of 2.

Adds uuid column to benchmark_test_cases and backfills all existing rows.
This groups the data operations together as a logical unit.

Next migration (010) will add constraints (NOT NULL + UNIQUE).

Revision ID: 009
Revises: 008
Create Date: 2025-10-29 11:40:00.000000

"""

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

# revision identifiers, used by Alembic.
revision: str = "009"
down_revision: Union[str, None] = "008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add uuid column and backfill existing rows."""

    # Step 1: Enable UUID extension (idempotent)
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')

    # Step 2: Add uuid column with DEFAULT generator
    # Column is nullable initially to allow safe deployment
    op.execute("""
        ALTER TABLE benchmark_test_cases
        ADD COLUMN IF NOT EXISTS uuid UUID DEFAULT uuid_generate_v4()
    """)

    # Step 3: Backfill all existing rows
    # WHERE clause makes this idempotent (safe to re-run)
    op.execute("""
        UPDATE benchmark_test_cases
        SET uuid = uuid_generate_v4()
        WHERE uuid IS NULL
    """)

    # Step 4: Verify backfill succeeded
    conn = op.get_bind()
    result = conn.execute(
        text("SELECT COUNT(*) as count FROM benchmark_test_cases WHERE uuid IS NULL")
    )
    row = result.fetchone()
    null_count = row[0] if row else 0

    if null_count > 0:
        raise Exception(
            f"❌ Backfill failed: {null_count} rows still have NULL uuid. "
            "Please investigate before proceeding to migration 010."
        )

    print("✅ Added uuid column and backfilled all existing test cases")
    print("   Next: Run migration 010 to add constraints (will create index)")


def downgrade() -> None:
    """Remove uuid column."""

    # Drop column (removes all UUIDs)
    # Note: Constraints/indexes are removed by migration 010 downgrade
    op.execute("ALTER TABLE benchmark_test_cases DROP COLUMN IF EXISTS uuid")

    print("✅ Removed uuid column from benchmark_test_cases table")
