"""
Template for common Alembic migration patterns

Copy and modify these examples for your migrations.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# Example: Add columns
def upgrade_add_columns():
    op.add_column("table_name", sa.Column("new_column", sa.String(255), nullable=True))
    op.add_column(
        "table_name",
        sa.Column("another_column", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade_add_columns():
    op.drop_column("table_name", "new_column")
    op.drop_column("table_name", "another_column")


# Example: Create table
def upgrade_create_table():
    op.create_table(
        "new_table",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("data", postgresql.JSONB(), nullable=True),
    )
    op.create_index("idx_new_table_name", "new_table", ["name"])


def downgrade_create_table():
    op.drop_index("idx_new_table_name")
    op.drop_table("new_table")


# Example: Raw SQL
def upgrade_raw_sql():
    op.execute("""
        ALTER TABLE users 
        ADD CONSTRAINT check_email_format 
        CHECK (email ~* '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}$')
    """)


def downgrade_raw_sql():
    op.execute("""
        ALTER TABLE users 
        DROP CONSTRAINT check_email_format
    """)


# Example: Modify column
def upgrade_modify_column():
    op.alter_column(
        "table_name",
        "column_name",
        type_=sa.String(500),  # Change type
        nullable=False,  # Change nullability
        server_default="default_value",  # Add default
    )


def downgrade_modify_column():
    op.alter_column(
        "table_name",
        "column_name",
        type_=sa.String(255),
        nullable=True,
        server_default=None,
    )


# Example: Add indexes
def upgrade_add_indexes():
    op.create_index("idx_table_column", "table_name", ["column_name"])
    op.create_index("idx_table_multi", "table_name", ["col1", "col2"])


def downgrade_add_indexes():
    op.drop_index("idx_table_column")
    op.drop_index("idx_table_multi")


# Example: Add foreign key
def upgrade_add_fk():
    op.create_foreign_key(
        "fk_child_parent",
        "child_table",
        "parent_table",
        ["parent_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade_add_fk():
    op.drop_constraint("fk_child_parent", "child_table")
