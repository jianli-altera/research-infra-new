-- PostgreSQL schema for Shortcut benchmark traces
-- To be deployed in shortcut-infra CloudSQL instance

-- Enable UUID extension for generating IDs
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Tasks table - stores benchmark task definitions
CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,  -- e.g., "Task_35"
    description TEXT,
    tags TEXT[],
    initial_files TEXT[],
    reference_data_files TEXT[],
    golden_files TEXT[],
    golden_query TEXT,
    golden_diff TEXT,
    source TEXT,  -- "benchmark", "snorkel", "richard"
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    metadata JSONB
);

-- Agent traces table - stores conversation history and execution details
CREATE TABLE IF NOT EXISTS agent_traces (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    agent_name TEXT NOT NULL,  -- "verifier", "shortcut", "longcut"
    trace_id TEXT NOT NULL UNIQUE,
    message_history JSONB NOT NULL,  -- Array of conversation messages
    tools JSONB,
    model TEXT NOT NULL,
    langgraph_trace JSONB,  -- Full LangSmith/LangGraph trace data
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Unified traces table - stores both user and benchmark execution traces
CREATE TABLE IF NOT EXISTS traces (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    trace_type TEXT NOT NULL CHECK (trace_type IN ('user', 'benchmark')),
    
    -- Common fields for all trace types
    agent_trace_id UUID REFERENCES agent_traces(id),
    output_files TEXT[],
    code_execution_environment TEXT,  -- "excel", "spreadjs"
    started_at TIMESTAMP WITH TIME ZONE,
    ended_at TIMESTAMP WITH TIME ZONE,
    duration_ms FLOAT,
    metadata JSONB,  -- share_link, video_file, network_trace
    execution_context JSONB,  -- deployment info, environment, version
    source TEXT NOT NULL,  -- "user", "benchmark"
    
    -- User trace specific fields
    initial_files TEXT[],  -- Only for user traces
    
    -- Benchmark trace specific fields  
    benchmark_run_id TEXT,  -- Only for benchmark traces, e.g., "benchmark_20250905_173344_986a1a5c"
    task_id TEXT,  -- Only for benchmark traces, references tasks.task_id
    verification_ids TEXT[],  -- Only for benchmark traces, e.g., ["verification_0", "verification_1"]
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT user_trace_requirements CHECK (
        (trace_type = 'user' AND initial_files IS NOT NULL) OR 
        (trace_type = 'benchmark')
    ),
    CONSTRAINT benchmark_trace_requirements CHECK (
        (trace_type = 'benchmark' AND benchmark_run_id IS NOT NULL AND task_id IS NOT NULL) OR 
        (trace_type = 'user')
    ),
    
    -- Unique constraint for benchmark traces
    UNIQUE(benchmark_run_id, task_id)
);

-- Verification results table - stores verification scores and traces
CREATE TABLE IF NOT EXISTS verification_results (
    verification_id TEXT NOT NULL,  -- e.g., "verification_0"
    trace_id UUID NOT NULL REFERENCES traces(id) ON DELETE CASCADE,
    task_id TEXT NOT NULL,  -- e.g., "Task_35" (denormalized for easy querying)
    benchmark_run_id TEXT NOT NULL,  -- e.g., "benchmark_20250905_173344_986a1a5c"
    type TEXT,  -- "human", "agent", "programmatic"
    score FLOAT,
    reason TEXT,
    output_files TEXT[],
    verifier_trace_id UUID REFERENCES agent_traces(id),
    started_at TIMESTAMP WITH TIME ZONE,
    ended_at TIMESTAMP WITH TIME ZONE,
    duration_ms FLOAT,
    metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    
    -- Composite primary key
    PRIMARY KEY (trace_id, verification_id)
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_tasks_task_id ON tasks(task_id);
CREATE INDEX IF NOT EXISTS idx_tasks_tags ON tasks USING GIN(tags);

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

