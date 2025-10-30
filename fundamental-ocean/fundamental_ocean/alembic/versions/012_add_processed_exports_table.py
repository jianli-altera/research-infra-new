"""add processed_exports table for tracking LangSmith export processing

This table tracks which LangSmith bulk exports have been processed to enable:
- Non-blocking export creation (don't wait for completion)
- Idempotent backfills (reuse existing exports)
- Stateless polling (query LangSmith API as source of truth)
- Fault tolerance (retry failed processing)

The export_id is the UUID from LangSmith's bulk export API.

Revision ID: 012
Revises: 011
Create Date: 2025-10-30 00:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "012"
down_revision: Union[str, None] = "011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create processed_exports table."""

    op.execute("""
        CREATE TABLE IF NOT EXISTS processed_exports (
            export_id UUID PRIMARY KEY,
            project VARCHAR(255) NOT NULL,
            start_time TIMESTAMPTZ NOT NULL,
            end_time TIMESTAMPTZ NOT NULL,
            processed_at TIMESTAMPTZ DEFAULT NOW(),
            file_count INTEGER,
            thread_count INTEGER
        );
    """)

    # Index for querying by project
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_processed_exports_project
        ON processed_exports(project);
    """)

    # Index for querying by time range
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_processed_exports_time
        ON processed_exports(start_time, end_time);
    """)

    print(
        "✅ Created processed_exports table with indexes:\n"
        "   - export_id (UUID PRIMARY KEY)\n"
        "   - project (VARCHAR(255))\n"
        "   - start_time, end_time (TIMESTAMPTZ)\n"
        "   - processed_at (TIMESTAMPTZ)\n"
        "   - file_count, thread_count (INTEGER)\n"
        "   - idx_processed_exports_project\n"
        "   - idx_processed_exports_time"
    )


def downgrade() -> None:
    """Drop processed_exports table."""

    op.execute("""
        DROP INDEX IF EXISTS idx_processed_exports_time;
    """)

    op.execute("""
        DROP INDEX IF EXISTS idx_processed_exports_project;
    """)

    op.execute("""
        DROP TABLE IF EXISTS processed_exports;
    """)

    print("✅ Dropped processed_exports table and indexes")
