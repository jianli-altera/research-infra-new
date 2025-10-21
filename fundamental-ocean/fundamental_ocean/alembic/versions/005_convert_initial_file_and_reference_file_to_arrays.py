"""convert initial_file and reference_file to arrays

Converts single file fields to array fields to support multiple files:
- initial_file (TEXT) → initial_files (TEXT[])
- reference_file (TEXT) → reference_files (TEXT[])

Existing data is migrated by wrapping single values in arrays.

Revision ID: 005
Revises: 003
Create Date: 2025-10-15 15:14:35.413177

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "005"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Convert initial_file and reference_file from TEXT to TEXT[].
    Migrates existing data by wrapping single values in arrays.
    """

    # Step 1: Add new array columns
    op.execute("""
        ALTER TABLE benchmark_test_cases
        ADD COLUMN IF NOT EXISTS initial_files TEXT[],
        ADD COLUMN IF NOT EXISTS reference_files TEXT[]
    """)

    # Step 2: Migrate existing data - wrap single values in arrays
    # Handle NULL values and empty strings appropriately
    op.execute("""
        UPDATE benchmark_test_cases
        SET initial_files = CASE
            WHEN initial_file IS NULL OR initial_file = '' THEN ARRAY[]::TEXT[]
            ELSE ARRAY[initial_file]
        END,
        reference_files = CASE
            WHEN reference_file IS NULL OR reference_file = '' THEN ARRAY[]::TEXT[]
            ELSE ARRAY[reference_file]
        END
    """)

    # Step 3: Drop old columns
    op.execute("""
        ALTER TABLE benchmark_test_cases
        DROP COLUMN IF EXISTS initial_file,
        DROP COLUMN IF EXISTS reference_file
    """)

    print(
        "✅ Migrated initial_file → initial_files and reference_file → reference_files"
    )


def downgrade() -> None:
    """
    Revert TEXT[] back to TEXT.
    Extracts first element from arrays for backward compatibility.
    """

    # Step 1: Add back old single-value columns
    op.execute("""
        ALTER TABLE benchmark_test_cases
        ADD COLUMN IF NOT EXISTS initial_file TEXT,
        ADD COLUMN IF NOT EXISTS reference_file TEXT
    """)

    # Step 2: Migrate data back - extract first element from arrays
    # Empty arrays become empty strings
    op.execute("""
        UPDATE benchmark_test_cases
        SET initial_file = CASE
            WHEN initial_files IS NULL OR array_length(initial_files, 1) IS NULL THEN ''
            ELSE initial_files[1]
        END,
        reference_file = CASE
            WHEN reference_files IS NULL OR array_length(reference_files, 1) IS NULL THEN ''
            ELSE reference_files[1]
        END
    """)

    # Step 3: Drop array columns
    op.execute("""
        ALTER TABLE benchmark_test_cases
        DROP COLUMN IF EXISTS initial_files,
        DROP COLUMN IF EXISTS reference_files
    """)

    print(
        "✅ Reverted initial_files → initial_file and reference_files → reference_file"
    )
