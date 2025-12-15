"""add interrupted status to execution_status_enum

Adds 'interrupted' value to the execution_status_enum type.

This status is used for executions where the agent didn't finish responding
(e.g., the conversation ended with a tool_use stop_reason instead of end_turn).
These are distinct from completed executions and should not go through verification.

Revision ID: 022
Revises: 021
Create Date: 2025-12-15

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "022"
down_revision: Union[str, None] = "021"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add 'interrupted' value to execution_status_enum."""
    print("Adding 'interrupted' to execution_status_enum...")
    op.execute("""
        ALTER TYPE execution_status_enum ADD VALUE IF NOT EXISTS 'interrupted';
    """)
    print("✅ Added 'interrupted' to execution_status_enum")


def downgrade() -> None:
    """Remove 'interrupted' value from execution_status_enum.

    Note: PostgreSQL doesn't support removing values from ENUM types directly.
    This downgrade will fail if any rows use the 'interrupted' status.
    To fully downgrade, you would need to:
    1. Update any rows with 'interrupted' status to another value
    2. Create a new enum without 'interrupted'
    3. Alter the column to use the new enum
    4. Drop the old enum
    """
    print(
        "⚠️  Cannot remove 'interrupted' from enum directly in PostgreSQL.\n"
        "    Manual intervention required if downgrade is needed."
    )
