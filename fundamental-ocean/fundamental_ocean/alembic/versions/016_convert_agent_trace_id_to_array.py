"""Convert agent_trace_id to agent_trace_ids array

Revision ID: 016_convert_agent_trace_id_to_array
Revises: 015_add_status_column
Create Date: 2025-10-31

This migration converts the agent_trace_id column from a single UUID
to agent_trace_ids UUID[] to support multiple agent traces per execution.

Changes:
- Rename agent_trace_id to agent_trace_ids
- Change type from UUID to UUID[]
- Backfill existing data: convert single ID to array with one element
- Update indexes
- Foreign key will be removed since we can't have FK on array elements
"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "016"
down_revision = "015"
branch_label = None
depends_on = None


def upgrade() -> None:
    """Convert agent_trace_id to agent_trace_ids array."""

    # Step 1: Add new agent_trace_ids column as UUID array
    op.execute("""
        ALTER TABLE executions 
        ADD COLUMN agent_trace_ids UUID[]
    """)

    # Step 2: Backfill data - convert single agent_trace_id to array
    # If agent_trace_id is NULL, agent_trace_ids will be NULL
    # If agent_trace_id has a value, create an array with that single value
    op.execute("""
        UPDATE executions 
        SET agent_trace_ids = CASE 
            WHEN agent_trace_id IS NOT NULL THEN ARRAY[agent_trace_id]
            ELSE NULL
        END
    """)

    # Step 3: Drop the old foreign key constraint from agent_trace_id
    # Note: Arrays cannot have foreign key constraints, so we lose this constraint
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'executions_agent_trace_id_fkey'
                AND conrelid = 'executions'::regclass
            ) THEN
                ALTER TABLE executions
                DROP CONSTRAINT executions_agent_trace_id_fkey;
            END IF;
        END $$;
    """)

    # Step 4: Drop the old agent_trace_id column
    op.execute("""
        ALTER TABLE executions 
        DROP COLUMN agent_trace_id
    """)

    # Step 5: Create GIN index on the new array column for efficient lookups
    # GIN (Generalized Inverted Index) is optimal for array containment queries
    op.execute("""
        CREATE INDEX idx_executions_agent_trace_ids 
        ON executions USING GIN (agent_trace_ids)
    """)


def downgrade() -> None:
    """Revert agent_trace_ids array back to single agent_trace_id."""

    # Step 1: Add back the old agent_trace_id column
    op.execute("""
        ALTER TABLE executions 
        ADD COLUMN agent_trace_id UUID
    """)

    # Step 2: Backfill data - take the first element from array if it exists
    # This loses data if there are multiple agent traces, but that's expected in a downgrade
    op.execute("""
        UPDATE executions 
        SET agent_trace_id = CASE 
            WHEN agent_trace_ids IS NOT NULL AND array_length(agent_trace_ids, 1) > 0 
            THEN agent_trace_ids[1]
            ELSE NULL
        END
    """)

    # Step 3: Drop the GIN index on array column
    op.execute("""
        DROP INDEX IF EXISTS idx_executions_agent_trace_ids
    """)

    # Step 4: Drop the agent_trace_ids array column
    op.execute("""
        ALTER TABLE executions 
        DROP COLUMN agent_trace_ids
    """)

    # Step 5: Recreate the foreign key constraint on agent_trace_id
    op.execute("""
        ALTER TABLE executions 
        ADD CONSTRAINT executions_agent_trace_id_fkey 
        FOREIGN KEY (agent_trace_id) 
        REFERENCES agent_traces(id)
    """)
