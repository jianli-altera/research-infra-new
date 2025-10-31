"""Rename traces table to executions

Revision ID: 014_rename_traces_to_executions
Revises: 013_add_status_to_processed_exports
Create Date: 2025-10-30

This migration renames the 'traces' table to 'executions' to better reflect
the semantic meaning of the data. This includes:
- Renaming the table
- Updating all indexes
- Updating foreign key constraints from verification_results

Note: The Pydantic models already use "Execution" naming, so this brings
the database schema in line with the application layer.
"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "014"
down_revision = "013"
branch_label = None
depends_on = None


def upgrade() -> None:
    """Rename traces table to executions and update all related constraints."""

    # Step 1: Drop foreign key constraint from verification_results to traces
    # We need to drop and recreate it because it references the old table name
    op.drop_constraint(
        "verification_results_trace_id_fkey", "verification_results", type_="foreignkey"
    )

    # Step 2: Rename the table
    op.rename_table("traces", "executions")

    # Step 3: Recreate the foreign key constraint with the new table name
    op.create_foreign_key(
        "verification_results_execution_id_fkey",
        "verification_results",
        "executions",
        [
            "trace_id"
        ],  # Column name in verification_results (keeping as trace_id for now)
        ["id"],
        ondelete="CASCADE",
    )

    # Step 4: Rename all indexes
    # Original indexes from 001_initial_migration_existing_schema.py:
    # - idx_traces_trace_type
    # - idx_traces_task_id
    # - idx_traces_benchmark_run_id
    # - idx_traces_duration
    # - idx_traces_environment
    # - idx_traces_source

    op.execute("ALTER INDEX idx_traces_trace_type RENAME TO idx_executions_trace_type")
    op.execute("ALTER INDEX idx_traces_task_id RENAME TO idx_executions_task_id")
    op.execute(
        "ALTER INDEX idx_traces_benchmark_run_id RENAME TO idx_executions_benchmark_run_id"
    )
    op.execute("ALTER INDEX idx_traces_duration RENAME TO idx_executions_duration")
    op.execute(
        "ALTER INDEX idx_traces_environment RENAME TO idx_executions_environment"
    )
    op.execute("ALTER INDEX idx_traces_source RENAME TO idx_executions_source")

    # Step 5: Rename the primary key constraint
    op.execute("ALTER INDEX traces_pkey RENAME TO executions_pkey")

    # Step 6: Update check constraint name for trace_type
    # The constraint name might be automatically generated, so we'll use a conditional approach
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'traces_trace_type_check'
                AND conrelid = 'executions'::regclass
            ) THEN
                ALTER TABLE executions
                RENAME CONSTRAINT traces_trace_type_check TO executions_trace_type_check;
            END IF;
        END $$;
    """)

    # Step 7: Update user trace check constraint
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'traces_user_trace_check'
                AND conrelid = 'executions'::regclass
            ) THEN
                ALTER TABLE executions
                RENAME CONSTRAINT traces_user_trace_check TO executions_user_trace_check;
            END IF;
        END $$;
    """)

    # Step 8: Update benchmark trace check constraint
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'traces_benchmark_trace_check'
                AND conrelid = 'executions'::regclass
            ) THEN
                ALTER TABLE executions
                RENAME CONSTRAINT traces_benchmark_trace_check TO executions_benchmark_trace_check;
            END IF;
        END $$;
    """)


def downgrade() -> None:
    """Revert executions table back to traces."""

    # Step 1: Drop foreign key constraint from verification_results
    op.drop_constraint(
        "verification_results_execution_id_fkey",
        "verification_results",
        type_="foreignkey",
    )

    # Step 2: Rename the table back
    op.rename_table("executions", "traces")

    # Step 3: Recreate the original foreign key constraint
    op.create_foreign_key(
        "verification_results_trace_id_fkey",
        "verification_results",
        "traces",
        ["trace_id"],
        ["id"],
        ondelete="CASCADE",
    )

    # Step 4: Rename all indexes back
    op.execute("ALTER INDEX idx_executions_trace_type RENAME TO idx_traces_trace_type")
    op.execute("ALTER INDEX idx_executions_task_id RENAME TO idx_traces_task_id")
    op.execute(
        "ALTER INDEX idx_executions_benchmark_run_id RENAME TO idx_traces_benchmark_run_id"
    )
    op.execute("ALTER INDEX idx_executions_duration RENAME TO idx_traces_duration")
    op.execute(
        "ALTER INDEX idx_executions_environment RENAME TO idx_traces_environment"
    )
    op.execute("ALTER INDEX idx_executions_source RENAME TO idx_traces_source")

    # Step 5: Rename the primary key constraint back
    op.execute("ALTER INDEX executions_pkey RENAME TO traces_pkey")

    # Step 6: Rename check constraints back
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'executions_trace_type_check'
                AND conrelid = 'traces'::regclass
            ) THEN
                ALTER TABLE traces
                RENAME CONSTRAINT executions_trace_type_check TO traces_trace_type_check;
            END IF;
        END $$;
    """)

    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'executions_user_trace_check'
                AND conrelid = 'traces'::regclass
            ) THEN
                ALTER TABLE traces
                RENAME CONSTRAINT executions_user_trace_check TO traces_user_trace_check;
            END IF;
        END $$;
    """)

    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'executions_benchmark_trace_check'
                AND conrelid = 'traces'::regclass
            ) THEN
                ALTER TABLE traces
                RENAME CONSTRAINT executions_benchmark_trace_check TO traces_benchmark_trace_check;
            END IF;
        END $$;
    """)
