# Database Schema Reference

Complete PostgreSQL schema for fundamental-ocean.

## Overview

Six tables tracking benchmarks, agent execution traces, verifications, and repository metadata.

**Schema Version**: Migration 005 (current head)
**Database**: PostgreSQL with uuid-ossp extension
**Created**: [001_initial_migration_existing_schema.py](../../alembic/versions/001_initial_migration_existing_schema.py)

## Table Relationships

```
benchmark_test_cases (task_id)
        ↓
    executions (task_id) ←─── agent_traces (id)
        ↓                      ↑
verification_results ──────────┘

ocean_benchmark_runs (run_id)
        ↓
    executions (benchmark_run_id)

repodata (standalone)
```

## Tables

### 1. benchmark_test_cases

**Purpose**: Benchmark task definitions

**Primary Key**: `task_id` (TEXT)

**Created**: [001:27-47](../../alembic/versions/001_initial_migration_existing_schema.py#L27-L47)
**Modified**: [005:32-58](../../alembic/versions/005_convert_initial_file_and_reference_file_to_arrays.py#L32-L58)

#### Key Fields

| Column | Type | Description |
|--------|------|-------------|
| `task_id` | TEXT | Unique identifier (e.g., "spreadsheet_bench_13-1") |
| `user_query` | TEXT | Task question/prompt |
| `tags` | JSONB | Categorization (difficulty, domain, etc.) |
| `initial_files` | TEXT[] | Initial file paths |
| `reference_files` | TEXT[] | Reference file paths |
| `extracted_ranges` | JSONB | Cell ranges to verify |
| `golden_query` | TEXT | Expected solution |
| `verifiers_dict` | JSONB | Verification logic |
| `metadata` | JSONB | Additional task metadata |

#### Indexes

```sql
idx_benchmark_test_cases_task_id (task_id)
idx_benchmark_test_cases_tags (tags) USING GIN
idx_benchmark_test_cases_extracted_ranges (extracted_ranges) USING GIN
```

---

### 2. agent_traces

**Purpose**: Complete agent execution traces

**Primary Key**: `id` (UUID, auto-generated)
**Unique**: `trace_id` (TEXT)

**Created**: [001:49-61](../../alembic/versions/001_initial_migration_existing_schema.py#L49-L61)

#### Key Fields

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID | Auto-generated identifier |
| `agent_name` | TEXT | Agent name (e.g., "longcut", "shortcut") |
| `trace_id` | TEXT | Unique trace identifier |
| `message_history` | JSONB | Complete message exchange |
| `tools` | JSONB | Tools available/used |
| `model` | TEXT | Model identifier |
| `langgraph_trace` | JSONB | LangGraph execution trace |

#### Indexes

```sql
idx_agent_traces_agent_name (agent_name)
idx_agent_traces_model (model)
idx_agent_traces_trace_id (trace_id)
```

---

### 3. executions

**Purpose**: Central execution records (user or benchmark)

**Primary Key**: `id` (UUID, auto-generated)
**Foreign Key**: `agent_trace_id` → agent_traces(id)

**Created**: [001:64-92](../../alembic/versions/001_initial_migration_existing_schema.py#L64-L92)
**Modified**: [002:24-27](../../alembic/versions/002_remove_traces_unique_constraint.py#L24-L27)
**Renamed**: [014](../../alembic/versions/014_rename_traces_to_executions.py) - Renamed from `traces` to `executions`

#### Key Fields

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID | Auto-generated identifier |
| `trace_type` | TEXT | "user" or "benchmark" (CHECK constraint) |
| `agent_trace_id` | UUID | Links to agent_traces |
| `output_files` | TEXT[] | Generated output files |
| `code_execution_environment` | TEXT | Environment (e.g., "spreadjs") |
| `started_at` | TIMESTAMP WITH TIME ZONE | Start time |
| `ended_at` | TIMESTAMP WITH TIME ZONE | End time |
| `duration_ms` | FLOAT | Duration in milliseconds |
| `benchmark_run_id` | TEXT | Benchmark run (required for benchmark traces) |
| `task_id` | TEXT | Task identifier (required for benchmark traces) |
| `verification_ids` | TEXT[] | Verification result IDs |

#### Constraints

- User traces must have `initial_files`
- Benchmark traces must have `benchmark_run_id` and `task_id`

#### Indexes

```sql
idx_executions_trace_type (trace_type)
idx_executions_task_id (task_id)
idx_executions_benchmark_run_id (benchmark_run_id)
idx_executions_duration (duration_ms)
idx_executions_environment (code_execution_environment)
idx_executions_source (source)
```

---

### 4. verification_results

**Purpose**: Verification outcomes for benchmark executions

**Primary Key**: `(trace_id, verification_id)` (composite)
**Foreign Keys**:
- `trace_id` → executions(id) ON DELETE CASCADE
- `verifier_trace_id` → agent_traces(id)

**Created**: [001:95-113](../../alembic/versions/001_initial_migration_existing_schema.py#L95-L113)

#### Key Fields

| Column | Type | Description |
|--------|------|-------------|
| `verification_id` | TEXT | Unique verification ID (part of PK) |
| `trace_id` | UUID | Links to traces (part of PK) |
| `task_id` | TEXT | Task being verified |
| `benchmark_run_id` | TEXT | Benchmark run ID |
| `type` | TEXT | Verification type |
| `score` | FLOAT | Score (typically 0.0 to 10.0) |
| `reason` | TEXT | Explanation of score |
| `verifier_trace_id` | UUID | Verifier agent trace |
| `duration_ms` | FLOAT | Verification duration |

#### Indexes

```sql
idx_verification_results_score (score)
idx_verification_results_type (type)
idx_verification_results_task_id (task_id)
idx_verification_results_benchmark_run_id (benchmark_run_id)
idx_verification_results_trace_id (trace_id)
```

---

### 5. repodata

**Purpose**: Repository metadata for reproducibility

**Primary Key**: `id` (UUID, auto-generated)

**Created**: [001:116-131](../../alembic/versions/001_initial_migration_existing_schema.py#L116-L131)

#### Key Fields

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID | Auto-generated identifier |
| `repo_name` | TEXT | Repository name |
| `repo_url` | TEXT | Repository URL |
| `repo_commit` | TEXT | Git commit SHA |
| `repo_commit_timestamp` | TIMESTAMP WITH TIME ZONE | Commit timestamp |
| `commit_author_name` | TEXT | Author name |
| `commit_author_email` | TEXT | Author email |
| `base_branch` | TEXT | Branch name |
| `tags` | TEXT[] | Git tags |
| `metadata` | JSONB | Additional metadata |

#### Indexes

```sql
idx_repodata_repo_name (repo_name)
idx_repodata_repo_commit (repo_commit)
idx_repodata_base_branch (base_branch)
idx_repodata_commit_author_name (commit_author_name)
idx_repodata_repo_commit_timestamp (repo_commit_timestamp)
idx_repodata_tags (tags) USING GIN
```

---

### 6. ocean_benchmark_runs

**Purpose**: Benchmark run orchestration and status tracking

**Primary Key**: `run_id` (TEXT)

**Created**: [004:32-54](../../alembic/versions/004_add_ocean_benchmark_runs_table.py#L32-L54)

#### Key Fields

| Column | Type | Description |
|--------|------|-------------|
| `run_id` | TEXT | Unique run identifier |
| `benchmark_type` | TEXT | Benchmark type (e.g., "shortcut", "longcut") |
| `task_runs` | JSONB | Array of TaskRun objects (default: []) |
| `agent_commit_id` | TEXT | Git commit SHA of agent code |
| `api_url` | TEXT | API endpoint for execution |
| `status` | TEXT | Overall run status |
| `status_by_execution_id` | JSONB | Map of execution_id → status (default: {}) |
| `metadata` | JSONB | Additional run metadata (default: {}) |

#### Indexes

```sql
idx_ocean_benchmark_runs_status (status)
idx_ocean_benchmark_runs_benchmark_type (benchmark_type)
idx_ocean_benchmark_runs_created_at (created_at)
idx_ocean_benchmark_runs_agent_commit_id (agent_commit_id)
idx_ocean_benchmark_runs_updated_at (updated_at)
```

---

## Common Queries

### Get Execution with Full Details

```sql
SELECT
    t.id, t.trace_type, t.task_id, t.duration_ms,
    at.agent_name, at.model,
    vr.score, vr.reason,
    btc.user_query
FROM executions t
LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
LEFT JOIN verification_results vr ON t.id = vr.trace_id
LEFT JOIN benchmark_test_cases btc ON t.task_id = btc.task_id
WHERE t.id = '660e8400-e29b-41d4-a716-446655440000';
```

### Get Benchmark Run Summary

```sql
SELECT
    obr.run_id,
    obr.benchmark_type,
    COUNT(DISTINCT t.id) as total_traces,
    AVG(vr.score) as avg_score,
    AVG(t.duration_ms) as avg_duration_ms
FROM ocean_benchmark_runs obr
LEFT JOIN executions t ON t.benchmark_run_id = obr.run_id
LEFT JOIN verification_results vr ON vr.trace_id = t.id
WHERE obr.run_id = 'run_20241021'
GROUP BY obr.run_id, obr.benchmark_type;
```

### Get Agent Performance by Model

```sql
SELECT
    at.model,
    COUNT(DISTINCT t.id) as num_executions,
    AVG(vr.score) as avg_score,
    AVG(t.duration_ms) as avg_duration_ms
FROM agent_traces at
JOIN executions t ON t.agent_trace_id = at.id
LEFT JOIN verification_results vr ON vr.trace_id = t.id
GROUP BY at.model
ORDER BY avg_score DESC;
```

## Data Types

### JSONB Columns

PostgreSQL JSONB for flexible, queryable JSON data:

**Querying JSONB**:
```sql
-- Query by JSON field
SELECT * FROM benchmark_test_cases WHERE tags->>'difficulty' = 'hard';

-- Query nested JSON
SELECT * FROM executions WHERE metadata->'execution'->>'retry' = 'true';

-- Check if key exists
SELECT * FROM benchmark_test_cases WHERE tags ? 'domain';
```

### Array Columns

PostgreSQL arrays:

**Querying Arrays**:
```sql
-- Check if array contains value
SELECT * FROM benchmark_test_cases WHERE 'file.xlsx' = ANY(initial_files);

-- Get array length
SELECT task_id, array_length(initial_files, 1) FROM benchmark_test_cases;

-- Unnest array to rows
SELECT task_id, unnest(initial_files) as file_path FROM benchmark_test_cases;
```

## Schema Migration History

| Migration | Tables Modified | Changes |
|-----------|----------------|---------|
| 001 | Created 5 tables | Initial schema + indexes |
| 002 | executions (was traces) | Removed unique constraint on (benchmark_run_id, task_id) |
| 003 | benchmark_test_cases | Populated metadata field |
| 004 | Created ocean_benchmark_runs | New table for run tracking |
| 005 | benchmark_test_cases | Converted file fields to arrays |
| 014 | executions | Renamed table from traces to executions |

**Details**: [Migration History](./migration-history.md)

## Related Documentation

- [Migration History](./migration-history.md) - Schema evolution details
- [Migration Guide](./migration-guide.md) - Creating new migrations
- [Migration Overview](./README.md) - Main documentation
