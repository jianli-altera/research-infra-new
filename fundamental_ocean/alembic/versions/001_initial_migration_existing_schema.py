"""Initial migration - existing schema

Revision ID: 001
Revises:
Create Date: 2025-10-10 12:33:49.000736

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema - creates initial tables for fundamental-ocean."""

    # Enable UUID extension
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')

    # Create benchmark_test_cases table
    op.execute("""
        CREATE TABLE IF NOT EXISTS benchmark_test_cases (
            task_id TEXT PRIMARY KEY,
            user_query TEXT,
            tags JSONB,
            initial_file TEXT,
            reference_file TEXT,
            extracted_ranges JSONB,
            golden_query TEXT,
            golden_diff TEXT,
            golden_query_hash TEXT,
            source TEXT,
            split TEXT,
            verifiers_dict JSONB,
            supplementary_files TEXT[],
            verification_script_path TEXT,
            metadata JSONB,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)

    # Create agent_traces table
    op.execute("""
        CREATE TABLE IF NOT EXISTS agent_traces (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            agent_name TEXT NOT NULL,
            trace_id TEXT NOT NULL UNIQUE,
            message_history JSONB NOT NULL,
            tools JSONB,
            model TEXT NOT NULL,
            langgraph_trace JSONB,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)

    # Create traces table
    op.execute("""
        CREATE TABLE IF NOT EXISTS traces (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            trace_type TEXT NOT NULL CHECK (trace_type IN ('user', 'benchmark')),
            agent_trace_id UUID REFERENCES agent_traces(id),
            output_files TEXT[],
            code_execution_environment TEXT,
            started_at TIMESTAMP WITH TIME ZONE,
            ended_at TIMESTAMP WITH TIME ZONE,
            duration_ms FLOAT,
            metadata JSONB,
            execution_context JSONB,
            source TEXT NOT NULL,
            initial_files TEXT[],
            benchmark_run_id TEXT,
            task_id TEXT,
            verification_ids TEXT[],
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
            CONSTRAINT user_trace_requirements CHECK (
                (trace_type = 'user' AND initial_files IS NOT NULL) OR 
                (trace_type = 'benchmark')
            ),
            CONSTRAINT benchmark_trace_requirements CHECK (
                (trace_type = 'benchmark' AND benchmark_run_id IS NOT NULL AND task_id IS NOT NULL) OR 
                (trace_type = 'user')
            ),
        )
    """)

    # Create verification_results table
    op.execute("""
        CREATE TABLE IF NOT EXISTS verification_results (
            verification_id TEXT NOT NULL,
            trace_id UUID NOT NULL REFERENCES traces(id) ON DELETE CASCADE,
            task_id TEXT NOT NULL,
            benchmark_run_id TEXT NOT NULL,
            type TEXT,
            score FLOAT,
            reason TEXT,
            output_files TEXT[],
            verifier_trace_id UUID REFERENCES agent_traces(id),
            started_at TIMESTAMP WITH TIME ZONE,
            ended_at TIMESTAMP WITH TIME ZONE,
            duration_ms FLOAT,
            metadata JSONB,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
            PRIMARY KEY (trace_id, verification_id)
        )
    """)

    # Create repodata table
    op.execute("""
        CREATE TABLE IF NOT EXISTS repodata (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            repo_name TEXT NOT NULL,
            repo_url TEXT NOT NULL,
            repo_commit TEXT NOT NULL,
            repo_commit_timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
            commit_author_name TEXT,
            commit_author_email TEXT,
            commit_message TEXT,
            base_branch TEXT,
            tags TEXT[],
            metadata JSONB,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)

    # Create indexes
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_benchmark_test_cases_task_id ON benchmark_test_cases(task_id);
        CREATE INDEX IF NOT EXISTS idx_benchmark_test_cases_tags ON benchmark_test_cases USING GIN(tags);
        CREATE INDEX IF NOT EXISTS idx_benchmark_test_cases_extracted_ranges ON benchmark_test_cases USING GIN(extracted_ranges);
        
        CREATE INDEX IF NOT EXISTS idx_agent_traces_agent_name ON agent_traces(agent_name);
        CREATE INDEX IF NOT EXISTS idx_agent_traces_model ON agent_traces(model);
        CREATE INDEX IF NOT EXISTS idx_agent_traces_trace_id ON agent_traces(trace_id);
        
        CREATE INDEX IF NOT EXISTS idx_traces_trace_type ON traces(trace_type);
        CREATE INDEX IF NOT EXISTS idx_traces_task_id ON traces(task_id);
        CREATE INDEX IF NOT EXISTS idx_traces_benchmark_run_id ON traces(benchmark_run_id);
        CREATE INDEX IF NOT EXISTS idx_traces_duration ON traces(duration_ms);
        CREATE INDEX IF NOT EXISTS idx_traces_environment ON traces(code_execution_environment);
        CREATE INDEX IF NOT EXISTS idx_traces_source ON traces(source);
        
        CREATE INDEX IF NOT EXISTS idx_verification_results_score ON verification_results(score);
        CREATE INDEX IF NOT EXISTS idx_verification_results_type ON verification_results(type);
        CREATE INDEX IF NOT EXISTS idx_verification_results_task_id ON verification_results(task_id);
        CREATE INDEX IF NOT EXISTS idx_verification_results_benchmark_run_id ON verification_results(benchmark_run_id);
        CREATE INDEX IF NOT EXISTS idx_verification_results_trace_id ON verification_results(trace_id);
        
        CREATE INDEX IF NOT EXISTS idx_repodata_repo_name ON repodata(repo_name);
        CREATE INDEX IF NOT EXISTS idx_repodata_repo_commit ON repodata(repo_commit);
        CREATE INDEX IF NOT EXISTS idx_repodata_base_branch ON repodata(base_branch);
        CREATE INDEX IF NOT EXISTS idx_repodata_commit_author_name ON repodata(commit_author_name);
        CREATE INDEX IF NOT EXISTS idx_repodata_repo_commit_timestamp ON repodata(repo_commit_timestamp);
        CREATE INDEX IF NOT EXISTS idx_repodata_tags ON repodata USING GIN(tags);
    """)


def downgrade() -> None:
    """Downgrade schema - drops all tables."""
    op.execute("DROP TABLE IF EXISTS verification_results CASCADE")
    op.execute("DROP TABLE IF EXISTS traces CASCADE")
    op.execute("DROP TABLE IF EXISTS agent_traces CASCADE")
    op.execute("DROP TABLE IF EXISTS benchmark_test_cases CASCADE")
    op.execute("DROP TABLE IF EXISTS repodata CASCADE")
