"""Dummy migration for testing Modal-based migration deployment

This is a no-op migration used to verify that the Modal migration function
works correctly in the deployment pipeline.

Revision ID: 021
Revises: 020
Create Date: 2025-12-04 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "021"
down_revision: Union[str, None] = "020"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """No-op migration for testing."""
    print("Running dummy migration 021 - this is a test migration")
    # This migration intentionally does nothing
    # It's used to verify the Modal migration deployment works
    pass


def downgrade() -> None:
    """No-op downgrade."""
    print("Downgrading dummy migration 021")
    pass
