"""add ocean_benchmark_runs table

Creates the ocean_benchmark_runs table for tracking benchmark run status and metadata:
- run_id (TEXT PRIMARY KEY) - Unique benchmark run identifier
- benchmark_type (TEXT) - Type of benchmark (shortcut, longcut, etc.)
- task_runs (JSONB) - Array of TaskRun objects
- status (TEXT) - Overall benchmark run status with CHECK constraint
- status_by_execution_id (JSONB) - Map of execution_id -> ExecutionStatusType
- Standard metadata fields (agent_commit_id, api_url, timestamps, etc.)

Revision ID: 004
Revises: 003
Create Date: 2025-01-15 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create ocean_benchmark_runs table with status tracking."""

    # Create ocean_benchmark_runs table
    op.execute("""
        CREATE TABLE ocean_benchmark_runs (
            run_id TEXT PRIMARY KEY,
            benchmark_type TEXT NOT NULL,
            task_runs JSONB NOT NULL DEFAULT '[]'::jsonb,
            agent_commit_id TEXT,
            api_url TEXT,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
            metadata JSONB DEFAULT '{}'::jsonb,
            status TEXT,
            status_by_execution_id JSONB DEFAULT '{}'::jsonb
        )
    """)

    # Create indexes for performance
    op.execute("""
        CREATE INDEX idx_ocean_benchmark_runs_status ON ocean_benchmark_runs(status);
        CREATE INDEX idx_ocean_benchmark_runs_benchmark_type ON ocean_benchmark_runs(benchmark_type);
        CREATE INDEX idx_ocean_benchmark_runs_created_at ON ocean_benchmark_runs(created_at);
        CREATE INDEX idx_ocean_benchmark_runs_agent_commit_id ON ocean_benchmark_runs(agent_commit_id);
        CREATE INDEX idx_ocean_benchmark_runs_updated_at ON ocean_benchmark_runs(updated_at);
    """)

    print("✅ Created ocean_benchmark_runs table with status tracking")


def downgrade() -> None:
    """Drop ocean_benchmark_runs table."""

    # Drop indexes first
    op.execute("""
        DROP INDEX IF EXISTS idx_ocean_benchmark_runs_status;
        DROP INDEX IF EXISTS idx_ocean_benchmark_runs_benchmark_type;
        DROP INDEX IF EXISTS idx_ocean_benchmark_runs_created_at;
        DROP INDEX IF EXISTS idx_ocean_benchmark_runs_agent_commit_id;
        DROP INDEX IF EXISTS idx_ocean_benchmark_runs_updated_at;
    """)

    # Drop table
    op.execute("DROP TABLE IF EXISTS ocean_benchmark_runs")

    print("✅ Dropped ocean_benchmark_runs table")
