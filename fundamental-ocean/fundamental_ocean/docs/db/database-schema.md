# Database Schema Reference

Comprehensive reference for the PostgreSQL database tables used in the Ocean SDK.

## Overview

The Ocean database stores benchmark execution data, agent traces, verification results, task definitions, and analysis results. This document provides detailed schema information for all tables.

## Main Tables

### executions (Executions)

**Purpose**: Stores execution records for both benchmark runs and user interactions.

**Primary Key**: `id` (UUID)

**Columns**:
```sql
CREATE TABLE executions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trace_type VARCHAR,              -- 'benchmark' or 'user'
    source VARCHAR,                   -- 'benchmark' or 'user'
    benchmark_run_id VARCHAR,         -- Links to benchmark run
    task_id VARCHAR,                  -- Links to task
    agent_trace_ids UUID[],           -- Array of agent trace UUIDs → agent_traces.id
    code_execution_environment VARCHAR, -- 'excel', 'spreadjs', etc.
    output_files TEXT[],              -- Array of output file paths
    metadata JSONB,                   -- Additional metadata
    execution_context JSONB,          -- Execution context data
    started_at TIMESTAMP,             -- Execution start time
    ended_at TIMESTAMP,               -- Execution end time
    duration_ms INTEGER,              -- Duration in milliseconds
    verification_ids TEXT[],          -- Array of verification IDs
    created_at TIMESTAMP DEFAULT NOW()
);
```

**Indexes**:
- `idx_executions_benchmark_run_id` on `benchmark_run_id`
- `idx_executions_task_id` on `task_id`
- `idx_executions_agent_trace_ids` on `agent_trace_ids` (GIN index for array operations)

**Migration Notes**:
- **v015**: Changed `agent_trace_id` (single UUID) to `agent_trace_ids` (UUID array) to support multiple agent traces per execution
- Foreign key constraint removed (PostgreSQL doesn't support FKs on array elements)
- Use GIN index for efficient array containment queries

**Naming Note**: `traces.id` is also referred to as `execution_id` in code.

### agent_traces (AI Agent Traces)

**Purpose**: Stores AI agent execution traces including conversation history and model information.

**Primary Key**: `id` (UUID)

**Columns**:
```sql
CREATE TABLE agent_traces (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_name VARCHAR,               -- 'shortcut', 'longcut', 'verifier'
    trace_id VARCHAR,                 -- Ocean/LangGraph trace identifier
    message_history JSONB,            -- Conversation messages
    tools JSONB,                      -- Tools configuration
    model VARCHAR,                    -- 'gpt-4', 'claude-3', etc.
    langgraph_trace JSONB,            -- LangGraph trace data
    created_at TIMESTAMP DEFAULT NOW()
);
```

**Naming Clarification**:
- `agent_traces.id` = Database UUID (foreign key in executions table)
- `agent_traces.trace_id` = Ocean/LangGraph application identifier

### verification_results

**Purpose**: Stores verification scores and results for executions.

**Primary Key**: `verification_id` (VARCHAR)

**Columns**:
```sql
CREATE TABLE verification_results (
    verification_id VARCHAR PRIMARY KEY, -- e.g., 'v0', 'v1', 'v2'
    trace_id UUID,                     -- FK → traces.id (the execution)
    task_id VARCHAR,
    benchmark_run_id VARCHAR,
    type VARCHAR,                      -- 'agent', 'human', 'programmatic'
    score DECIMAL(4, 2),              -- 0-10 score
    reason TEXT,                       -- Verification reasoning
    output_files TEXT[],               -- Verification output files
    verifier_trace_id UUID,            -- FK → agent_traces.id (verifier agent)
    started_at TIMESTAMP,
    ended_at TIMESTAMP,
    duration_ms INTEGER,
    metadata JSONB,
    created_at TIMESTAMP DEFAULT NOW()
);
```

**Indexes**:
- `idx_verification_results_trace_id` on `trace_id`
- `idx_verification_results_benchmark_run_id` on `benchmark_run_id`

**Naming Note**: `verification_results.trace_id` is a FK to `traces.id` (the execution being verified).

### benchmark_test_cases (Tasks)

**Purpose**: Stores task definitions for benchmarks.

**Primary Key**: `task_id` (VARCHAR)

**Columns**:
```sql
CREATE TABLE benchmark_test_cases (
    task_id VARCHAR PRIMARY KEY,
    user_query TEXT,                   -- Task description/query
    source VARCHAR,                    -- 'longcut', 'shortcut'
    split VARCHAR,                     -- 'train', 'test', 'val'
    tags JSONB,                        -- Array of tags
    initial_files TEXT[],              -- Initial input files (S3/GCS URLs)
    reference_files TEXT[],            -- Reference/expected files (S3/GCS URLs)
    metadata JSONB,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
```

**Indexes**:
- `idx_benchmark_test_cases_split` on `split`
- `idx_benchmark_test_cases_source` on `source`
- `idx_benchmark_test_cases_tags` on `tags` (GIN index for JSONB)

### ocean_benchmark_runs

**Purpose**: Tracks benchmark run metadata and status.

**Primary Key**: `run_id` (VARCHAR)

**Columns**:
```sql
CREATE TABLE ocean_benchmark_runs (
    run_id VARCHAR PRIMARY KEY,        -- e.g., 'benchmark_20250101_120000_abc12345'
    benchmark_type VARCHAR,            -- 'longcut', 'shortcut'
    task_runs JSONB,                   -- Task-level status tracking
    agent_commit_id VARCHAR,           -- Agent code commit hash
    api_url VARCHAR,                   -- API endpoint used
    status VARCHAR,                    -- 'pending', 'running', 'completed'
    status_by_execution_id JSONB,      -- Per-execution status
    metadata JSONB,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),

    -- Computed fields from view
    total_tasks INTEGER,
    completed_stage1 INTEGER,
    failed_stage1 INTEGER,
    completed_verifications INTEGER,
    completed_programmatic INTEGER,
    expected_verifications_per_task INTEGER,
    expected_programmatic_per_task INTEGER,
    fully_complete BOOLEAN,
    completed_at TIMESTAMP,
    target_url VARCHAR
);
```

### execution_analysis

**Purpose**: Stores human or AI-generated analyses of executions.

**Composite Primary Key**: `(benchmark_run_id, task_id)` or `(trace_ids)`

**Columns**:
```sql
CREATE TABLE execution_analysis (
    benchmark_run_id VARCHAR,
    task_id VARCHAR,
    trace_ids TEXT[],                  -- Array of execution IDs analyzed
    analysis TEXT,                     -- Analysis content
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),

    PRIMARY KEY (benchmark_run_id, task_id)
    -- OR unique constraint on trace_ids for user executions
);
```

### repodata

**Purpose**: Stores repository commit information and metadata.

**Primary Key**: `id` (UUID)

**Columns**:
```sql
CREATE TABLE repodata (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    repo_name VARCHAR,                 -- Repository name
    repo_commit VARCHAR,               -- Commit hash
    branch VARCHAR,                    -- Branch name
    commit_author_name VARCHAR,        -- Commit author
    repo_commit_timestamp TIMESTAMP,   -- Commit timestamp
    metadata JSONB,                    -- Additional metadata (tools, etc.)
    created_at TIMESTAMP DEFAULT NOW()
);
```

**Indexes**:
- `idx_repodata_repo_name` on `repo_name`
- `idx_repodata_repo_commit` on `repo_commit`
- `idx_repodata_branch` on `branch`

## Table Relationships

```
ocean_benchmark_runs
    ↓ (benchmark_run_id)
traces (executions)
    ├→ agent_traces (agent_trace_id FK)
    ↓ (id = trace_id FK)
verification_results
    ├→ agent_traces (verifier_trace_id FK)
    └→ benchmark_test_cases (task_id)

execution_analysis
    ├→ traces (trace_ids array)
    └→ benchmark_test_cases (task_id)

repodata (standalone, referenced by benchmark runs)
```

## Naming Conventions

### ID Fields Clarification

**Common Source of Confusion**:
- `traces.id` = Database UUID, also called `execution_id`
- `agent_traces.id` = Database UUID for agent trace record
- `agent_traces.trace_id` = Ocean/LangGraph application trace identifier
- `verification_results.trace_id` = FK to `traces.id` (the execution)

**Why This Matters**:
```python
# Creating execution returns database ID
result = ocean.executions.create(execution)
print(result.id)  # This is traces.id (UUID)
print(result.trace_id)  # This is agent_traces.trace_id (application ID)

# Querying by execution_id uses traces.id
execution = ocean.executions.get(execution_id=result.id)

# Verifications link to execution via trace_id (which is traces.id)
verification_results.trace_id → traces.id
```

## JSONB Fields

### message_history Format

**Table**: `agent_traces.message_history`

**Format**:
```json
[
    {
        "role": "user",
        "content": "Create a pivot table with monthly sales"
    },
    {
        "role": "assistant",
        "content": "I'll help you create that pivot table. First, let me...",
        "tool_calls": [...]
    }
]
```

### tags Format

**Table**: `benchmark_test_cases.tags`

**Format**:
```json
["spreadsheet", "pivot-table", "difficult", "data-analysis"]
```

**Querying**:
```sql
-- Check if task has specific tag
WHERE EXISTS (
    SELECT 1 FROM jsonb_array_elements_text(tags) AS tag
    WHERE tag = 'spreadsheet'
)

-- Check if task has ANY of multiple tags
WHERE EXISTS (
    SELECT 1 FROM jsonb_array_elements_text(tags) AS tag
    WHERE tag = ANY(ARRAY['spreadsheet', 'pivot'])
)
```

### metadata Format

**Tables**: `traces.metadata`, `benchmark_test_cases.metadata`, `verification_results.metadata`

**Format**: Flexible key-value pairs
```json
{
    "version": "2.0",
    "notes": "Updated run with new agent",
    "custom_field": "custom_value"
}
```

### task_runs Format

**Table**: `ocean_benchmark_runs.task_runs`

**Format**:
```json
{
    "Task_1": {
        "status": "completed",
        "execution_id": "abc-123-uuid"
    },
    "Task_2": {
        "status": "running",
        "execution_id": "def-456-uuid"
    }
}
```

## Common Query Patterns

### Get Executions with High Scores

```sql
SELECT
    t.id as execution_id,
    t.task_id,
    t.benchmark_run_id,
    AVG(vr.score) as avg_score
FROM executions t
LEFT JOIN verification_results vr ON t.id = vr.trace_id
WHERE t.benchmark_run_id = 'benchmark_123'
GROUP BY t.id, t.task_id, t.benchmark_run_id
HAVING AVG(vr.score) >= 9.0
ORDER BY avg_score DESC;
```

### Get Agent Conversation History

```sql
SELECT
    at.agent_name,
    at.model,
    at.message_history
FROM agent_traces at
JOIN executions t ON at.id = t.agent_trace_id
WHERE t.id = 'abc-123-uuid';
```

### Get Tasks by Tags

```sql
SELECT task_id, user_query, tags
FROM benchmark_test_cases
WHERE EXISTS (
    SELECT 1 FROM jsonb_array_elements_text(tags) AS tag
    WHERE tag = ANY(ARRAY['spreadsheet', 'pivot'])
);
```

## Related Documentation

- [Database Module Overview](./README.md)
- [Architecture](./architecture.md)
- [Executions API](./executions.md)
- [Advanced Usage](./advanced-usage.md)
