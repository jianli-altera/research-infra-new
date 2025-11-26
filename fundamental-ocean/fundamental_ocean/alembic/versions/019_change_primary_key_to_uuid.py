"""change primary key from task_id to uuid for soft delete support

This migration enables the soft-delete pattern where:
- Multiple rows can have the same task_id (one ACTIVE, multiple INACTIVE)
- UUID becomes the unique identifier for each task version
- A partial unique index ensures only one ACTIVE task per task_id

Revision ID: 019
Revises: 018
Create Date: 2025-11-24 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "019"
down_revision: Union[str, None] = "018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Change primary key from task_id to uuid and add partial unique index."""

    # Step 1: Drop the existing primary key constraint on task_id
    # The constraint name follows PostgreSQL naming convention: tablename_pkey
    op.execute("""
        ALTER TABLE benchmark_test_cases
        DROP CONSTRAINT benchmark_test_cases_pkey
    """)

    # Step 2: Make uuid the primary key
    # uuid already has NOT NULL and UNIQUE constraints from migration 010
    # We need to drop the unique constraint first, then add primary key
    op.execute("""
        ALTER TABLE benchmark_test_cases
        DROP CONSTRAINT IF EXISTS uq_benchmark_test_cases_uuid
    """)

    op.execute("""
        ALTER TABLE benchmark_test_cases
        ADD PRIMARY KEY (uuid)
    """)

    # Step 3: Add partial unique index on task_id WHERE status = 'ACTIVE'
    # This ensures only one ACTIVE task per task_id while allowing
    # multiple INACTIVE tasks with the same task_id
    op.execute("""
        CREATE UNIQUE INDEX uq_benchmark_test_cases_task_id_active
        ON benchmark_test_cases (task_id)
        WHERE status = 'ACTIVE'
    """)

    # Step 4: Add regular index on task_id for efficient lookups
    # (non-unique since multiple INACTIVE tasks can share task_id)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_benchmark_test_cases_task_id
        ON benchmark_test_cases (task_id)
    """)

    print("=" * 80)
    print("Migration 019: Primary key changed from task_id to uuid")
    print("  - uuid is now PRIMARY KEY")
    print("  - task_id has partial unique index (only for ACTIVE tasks)")
    print("  - Multiple INACTIVE tasks can share the same task_id")
    print("=" * 80)


def downgrade() -> None:
    """Revert to task_id as primary key."""

    # Step 1: Drop the indexes we created
    op.execute("""
        DROP INDEX IF EXISTS uq_benchmark_test_cases_task_id_active
    """)

    op.execute("""
        DROP INDEX IF EXISTS ix_benchmark_test_cases_task_id
    """)

    # Step 2: Drop the uuid primary key
    op.execute("""
        ALTER TABLE benchmark_test_cases
        DROP CONSTRAINT benchmark_test_cases_pkey
    """)

    # Step 3: Re-add unique constraint on uuid (from migration 010)
    op.execute("""
        ALTER TABLE benchmark_test_cases
        ADD CONSTRAINT uq_benchmark_test_cases_uuid UNIQUE (uuid)
    """)

    # Step 4: Re-add task_id as primary key
    # NOTE: This will fail if there are duplicate task_ids!
    # You may need to manually resolve duplicates before downgrading.
    op.execute("""
        ALTER TABLE benchmark_test_cases
        ADD PRIMARY KEY (task_id)
    """)

    print("=" * 80)
    print("Migration 019 DOWNGRADE: Reverted to task_id as primary key")
    print("  WARNING: This will fail if duplicate task_ids exist!")
    print("=" * 80)
