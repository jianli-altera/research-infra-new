-- Migration 005: Create execution_analysis table
-- Created: 2025-01-09
-- Description: Create table for storing execution analysis data

-- Execution analysis table - stores analysis of executions
CREATE TABLE IF NOT EXISTS execution_analysis (
    benchmark_run_id TEXT,  -- From BenchmarkExecution: benchmark_run_id
    task_id TEXT,  -- From task.json: task_id (e.g., "Task_35_run_1")
    trace_id TEXT,  -- From BaseExecution: AgentTrace: trace_id for UserExecution
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    analysis TEXT NOT NULL,  -- The analysis content

    -- Constraints
    CONSTRAINT execution_analysis_has_identifier CHECK (
        benchmark_run_id IS NOT NULL OR trace_id IS NOT NULL
    ),

    -- Unique constraint for benchmark traces
    UNIQUE(benchmark_run_id, task_id)
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_execution_analysis_benchmark_run_id ON execution_analysis(benchmark_run_id);
CREATE INDEX IF NOT EXISTS idx_execution_analysis_task_id ON execution_analysis(task_id);
CREATE INDEX IF NOT EXISTS idx_execution_analysis_trace_id ON execution_analysis(trace_id);
CREATE INDEX IF NOT EXISTS idx_execution_analysis_created_at ON execution_analysis(created_at);
CREATE INDEX IF NOT EXISTS idx_execution_analysis_updated_at ON execution_analysis(updated_at);

-- Add comments to describe the table and columns
COMMENT ON TABLE execution_analysis IS 'Stores analysis of executions, both benchmark and user executions';
COMMENT ON COLUMN execution_analysis.benchmark_run_id IS 'Reference to benchmark run ID for benchmark executions';
COMMENT ON COLUMN execution_analysis.task_id IS 'Reference to task ID for benchmark executions';
COMMENT ON COLUMN execution_analysis.trace_id IS 'Reference to trace ID for user executions';
COMMENT ON COLUMN execution_analysis.analysis IS 'The analysis content/text';
