"""add constraints to uuid column

RECOMMENDED 2-MIGRATION APPROACH: This is migration 2 of 2.

Adds NOT NULL and UNIQUE constraints to the uuid column.
This must run after migration 009 ensures all rows have UUIDs.

Grouping constraints together makes sense because they're both rules about
the data, not the data itself. They should be added after data is confirmed good.

Revision ID: 010
Revises: 009
Create Date: 2025-10-29 11:41:00.000000

"""

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

# revision identifiers, used by Alembic.
revision: str = "010"
down_revision: Union[str, None] = "009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add NOT NULL and UNIQUE constraints to uuid column."""

    conn = op.get_bind()

    # Pre-check 1: Verify no NULL uuids exist
    result = conn.execute(
        text("SELECT COUNT(*) as count FROM benchmark_test_cases WHERE uuid IS NULL")
    )
    row = result.fetchone()
    null_count = row[0] if row else 0

    if null_count > 0:
        raise Exception(
            f"❌ Cannot add NOT NULL constraint: {null_count} rows have NULL uuid. "
            "Please run migration 009 first or investigate data issues."
        )

    # Pre-check 2: Verify no duplicate UUIDs exist
    # (Should be impossible with uuid_generate_v4(), but good to verify)
    dup_result = conn.execute(
        text("""
        SELECT uuid, COUNT(*) as count
        FROM benchmark_test_cases
        GROUP BY uuid
        HAVING COUNT(*) > 1
        LIMIT 1
    """)
    )
    duplicate = dup_result.fetchone()

    if duplicate:
        raise Exception(
            f"❌ Cannot add UNIQUE constraint: Found duplicate UUID {duplicate[0]} "
            f"({duplicate[1]} occurrences). This should not happen with uuid_generate_v4(). "
            "Please investigate data integrity issues."
        )

    # Add NOT NULL constraint
    # This is fast - PostgreSQL just marks the column as NOT NULL
    op.execute("""
        ALTER TABLE benchmark_test_cases
        ALTER COLUMN uuid SET NOT NULL
    """)

    # Add UNIQUE constraint
    # This creates an implicit unique index
    op.execute("""
        ALTER TABLE benchmark_test_cases
        ADD CONSTRAINT uq_benchmark_test_cases_uuid UNIQUE (uuid)
    """)

    print("✅ Added NOT NULL and UNIQUE constraints to uuid column")
    print("=" * 80)
    print("✅ UUID implementation complete!")
    print("   Final schema: uuid UUID NOT NULL UNIQUE DEFAULT uuid_generate_v4()")
    print("=" * 80)


def downgrade() -> None:
    """Remove constraints from uuid column."""

    # Drop UNIQUE constraint first
    op.execute("""
        ALTER TABLE benchmark_test_cases
        DROP CONSTRAINT IF EXISTS uq_benchmark_test_cases_uuid
    """)

    # Drop NOT NULL constraint
    op.execute("""
        ALTER TABLE benchmark_test_cases
        ALTER COLUMN uuid DROP NOT NULL
    """)

    print("✅ Removed constraints from uuid column")
    print("   Column remains but is nullable and not unique")
