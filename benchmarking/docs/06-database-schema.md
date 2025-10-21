# Database Schema Documentation

**Last Updated:** 2025-01-20
**Database:** PostgreSQL 15+
**Target Audience:** Backend Engineers, Data Analysts

---

## Table of Contents

1. [Overview](#overview)
2. [Schema Diagram](#schema-diagram)
3. [Tables](#tables)
4. [Indexes](#indexes)
5. [Queries](#common-queries)
6. [Migrations](#migrations)
7. [Data Retention](#data-retention)

---

## Overview

The benchmarking system uses PostgreSQL for operational data storage with the following characteristics:

- **Primary Database:** Cloud SQL (Google Cloud Platform)
- **Backup Strategy:** Automated daily backups with 30-day retention
- **Replication:** Read replicas for analytics (future)
- **Connection Pooling:** Max 20 connections via DatabaseService
- **Archive Storage:** Fundamental Ocean for long-term data

### Design Principles

1. **Denormalization for Speed** - Duplicate data to avoid joins
2. **Atomic Counters** - Use PostgreSQL atomic operations for safety
3. **Minimal Schema Changes** - Add columns, don't modify existing
4. **Time-Series Optimized** - Indexes on timestamp columns
5. **JSON for Flexibility** - Use JSONB for evolving data structures

---

## Schema Diagram

```
┌─────────────────────────┐
│   benchmark_runs        │
│─────────────────────────│
│ benchmark_id (PK)       │◄──┐
│ status                  │   │
│ total_tasks             │   │
│ stage1_complete         │   │
│ stage1_failed           │   │
│ stage2_complete         │   │
│ created_at              │   │
│ updated_at              │   │
└─────────────────────────┘   │
                              │
                              │
┌─────────────────────────┐   │
│   test_cases            │   │
│─────────────────────────│   │
│ test_id (PK)            │   │
│ task_description        │   │
│ spreadsheet_template    │   │
│ golden_file             │   │
│ golden_diff             │   │
│ reference_data_files    │   │
│ tags (JSONB)            │   │
│ created_at              │   │
│ updated_at              │   │
└─────────────────────────┘   │
                              │
                              │
┌─────────────────────────┐   │
│   programmatic_scores   │   │
│─────────────────────────│   │
│ score_id (PK)           │   │
│ benchmark_id (FK)       │───┘
│ task_id                 │
│ run_number              │
│ score                   │
│ verification_type       │
│ golden_reason           │
│ annotated_output_file   │
│ execution_time_ms       │
│ created_at              │
└─────────────────────────┘
          │
          │
          │
┌─────────────────────────┐
│   benchmark_grading     │
│─────────────────────────│
│ item_id (PK)            │
│ benchmark_id (FK)       │───┘
│ task_id                 │
│ run_number              │
│ tester_name             │
│ tags (JSONB)            │
│ tabs_graded             │
│ accuracy_*_score        │
│ accuracy_comments       │
│ format_*_score          │
│ format_comments         │
│ created_at              │
│ updated_at              │
└─────────────────────────┘
```

---

## Tables

### 1. benchmark_runs

Tracks overall benchmark execution status.

**Schema:**
```sql
CREATE TABLE benchmark_runs (
    benchmark_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    total_tasks INTEGER NOT NULL DEFAULT 0,
    stage1_complete INTEGER NOT NULL DEFAULT 0,
    stage1_failed INTEGER NOT NULL DEFAULT 0,
    stage2_complete INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

**Columns:**

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `benchmark_id` | TEXT | No | Unique identifier for benchmark run (e.g., "benchmark_2025_01_20_001") |
| `status` | TEXT | No | Current status: "running", "completed", "failed", "partial" |
| `total_tasks` | INTEGER | No | Total number of tasks in this benchmark |
| `stage1_complete` | INTEGER | No | Number of tasks completed Stage 1 (execution) |
| `stage1_failed` | INTEGER | No | Number of tasks failed Stage 1 |
| `stage2_complete` | INTEGER | No | Number of verification runs completed |
| `created_at` | TIMESTAMP | No | When benchmark was created |
| `updated_at` | TIMESTAMP | No | Last update timestamp |

**Example Data:**
```sql
INSERT INTO benchmark_runs VALUES (
    'benchmark_2025_01_20_001',
    'running',
    10,  -- total_tasks
    7,   -- stage1_complete
    1,   -- stage1_failed
    5,   -- stage2_complete
    '2025-01-20 10:00:00',
    '2025-01-20 10:15:00'
);
```

**Usage Notes:**
- `stage1_complete + stage1_failed` should eventually equal `total_tasks`
- `stage2_complete` can exceed `total_tasks` if `num_verification_runs > 1`
- Status transitions: `running` → `completed` | `failed` | `partial`

---

### 2. test_cases

Stores test case definitions.

**Schema:**
```sql
CREATE TABLE test_cases (
    test_id TEXT PRIMARY KEY,
    task_description TEXT NOT NULL,
    spreadsheet_template_file TEXT NOT NULL,
    golden_file TEXT,
    golden_diff TEXT,
    reference_data_files JSONB DEFAULT '[]',
    tags JSONB DEFAULT '[]',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

**Columns:**

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `test_id` | TEXT | No | Unique test identifier (e.g., "test_001") |
| `task_description` | TEXT | No | Human-readable task description |
| `spreadsheet_template_file` | TEXT | No | GCS path to initial Excel file |
| `golden_file` | TEXT | Yes | GCS path to expected output (for verification) |
| `golden_diff` | TEXT | Yes | Description of expected changes |
| `reference_data_files` | JSONB | No | Array of GCS paths to supplementary files |
| `tags` | JSONB | No | Array of tags for categorization |
| `created_at` | TIMESTAMP | No | When test was created |
| `updated_at` | TIMESTAMP | No | Last update timestamp |

**Example Data:**
```sql
INSERT INTO test_cases VALUES (
    'test_income_statement_001',
    'Create a simple income statement with revenue, expenses, and net income',
    'gs://benchmark-data/test_income_statement_001_init.xlsx',
    'gs://benchmark-data/test_income_statement_001_golden.xlsx',
    'Expected: Income statement in Sheet1 with revenue in B2, expenses in B3-B5, net income in B6',
    '["gs://benchmark-data/revenue_data.csv"]'::jsonb,
    '["spreadsheet_benchmark", "finance"]'::jsonb,
    '2025-01-15 09:00:00',
    '2025-01-15 09:00:00'
);
```

**Usage Notes:**
- `golden_file` is optional but required for automated verification
- `tags` determines which verification strategy to use
- `reference_data_files` are additional context files for the agent

---

### 3. programmatic_scores

Stores automated verification scores.

**Schema:**
```sql
CREATE TABLE programmatic_scores (
    score_id SERIAL PRIMARY KEY,
    benchmark_id TEXT NOT NULL REFERENCES benchmark_runs(benchmark_id),
    task_id TEXT NOT NULL,
    run_number INTEGER NOT NULL,
    score NUMERIC(5,2) NOT NULL,
    verification_type TEXT NOT NULL,
    golden_reason TEXT,
    annotated_output_file TEXT,
    execution_time_ms INTEGER,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(benchmark_id, task_id, run_number)
);
```

**Columns:**

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `score_id` | SERIAL | No | Auto-incrementing primary key |
| `benchmark_id` | TEXT | No | Foreign key to benchmark_runs |
| `task_id` | TEXT | No | Task identifier (e.g., "test_001_run_1") |
| `run_number` | INTEGER | No | Run number (0-indexed) |
| `score` | NUMERIC(5,2) | No | Verification score (0.00-10.00) |
| `verification_type` | TEXT | No | Verifier used: "accuracy", "spreadsheetbench", etc. |
| `golden_reason` | TEXT | Yes | AI-generated explanation of score |
| `annotated_output_file` | TEXT | Yes | GCS path to colored diff file |
| `execution_time_ms` | INTEGER | Yes | Verification execution time |
| `created_at` | TIMESTAMP | No | When score was recorded |

**Example Data:**
```sql
INSERT INTO programmatic_scores VALUES (
    DEFAULT,  -- score_id auto-generated
    'benchmark_2025_01_20_001',
    'test_001_run_1',
    0,  -- run_number
    8.50,
    'accuracy',
    'Output matches expected format with 85% accuracy. Cell contents are correct but some formatting differs.',
    'gs://benchmark-data/annotated_test_001_run_1.xlsx',
    30000,
    '2025-01-20 10:05:00'
);
```

**Usage Notes:**
- UNIQUE constraint on `(benchmark_id, task_id, run_number)` prevents duplicates
- `score` is always between 0.00 and 10.00
- `golden_reason` is generated by Claude API
- `annotated_output_file` contains colored cells showing differences

---

### 4. benchmark_grading

Stores manual human grading of benchmark results.

**Schema:**
```sql
CREATE TABLE benchmark_grading (
    item_id SERIAL PRIMARY KEY,
    environment TEXT,
    tester_name TEXT NOT NULL,
    benchmark_id TEXT NOT NULL REFERENCES benchmark_runs(benchmark_id),
    task_id TEXT NOT NULL,
    run_number INTEGER NOT NULL,
    tags JSONB DEFAULT '[]',
    tabs_graded INTEGER DEFAULT 1,

    -- Accuracy Metrics
    accuracy_completeness_score NUMERIC(5,2),
    accuracy_cell_contents_score NUMERIC(5,2),
    accuracy_cell_placement_score NUMERIC(5,2),
    accuracy_comments TEXT,

    -- Format Metrics
    format_column_widths_score NUMERIC(5,2),
    format_alignment_score NUMERIC(5,2),
    format_decimal_places_score NUMERIC(5,2),
    format_colors_score NUMERIC(5,2),
    format_negative_numbers_score NUMERIC(5,2),
    format_thousands_separator_score NUMERIC(5,2),
    format_comments TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(benchmark_id, task_id, run_number, tester_name)
);
```

**Columns:**

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `item_id` | SERIAL | No | Auto-incrementing primary key |
| `environment` | TEXT | Yes | Environment: "dev", "staging", "prod" |
| `tester_name` | TEXT | No | Email of person grading |
| `benchmark_id` | TEXT | No | Foreign key to benchmark_runs |
| `task_id` | TEXT | No | Task identifier |
| `run_number` | INTEGER | No | Run number (0-indexed) |
| `tags` | JSONB | No | Tags from test case |
| `tabs_graded` | INTEGER | No | Number of Excel tabs graded |
| `accuracy_completeness_score` | NUMERIC(5,2) | Yes | Score for task completion (0-10) |
| `accuracy_cell_contents_score` | NUMERIC(5,2) | Yes | Score for correct cell values (0-10) |
| `accuracy_cell_placement_score` | NUMERIC(5,2) | Yes | Score for correct cell positions (0-10) |
| `accuracy_comments` | TEXT | Yes | Comments on accuracy |
| `format_column_widths_score` | NUMERIC(5,2) | Yes | Score for column width formatting (0-10) |
| `format_alignment_score` | NUMERIC(5,2) | Yes | Score for cell alignment (0-10) |
| `format_decimal_places_score` | NUMERIC(5,2) | Yes | Score for decimal formatting (0-10) |
| `format_colors_score` | NUMERIC(5,2) | Yes | Score for color formatting (0-10) |
| `format_negative_numbers_score` | NUMERIC(5,2) | Yes | Score for negative number formatting (0-10) |
| `format_thousands_separator_score` | NUMERIC(5,2) | Yes | Score for thousands separator (0-10) |
| `format_comments` | TEXT | Yes | Comments on formatting |
| `created_at` | TIMESTAMP | No | When grading was created |
| `updated_at` | TIMESTAMP | No | Last update timestamp (for re-grading) |

**Example Data:**
```sql
INSERT INTO benchmark_grading VALUES (
    DEFAULT,
    'prod',
    'engineer@altera.al',
    'benchmark_2025_01_20_001',
    'test_001',
    0,
    '["spreadsheet_benchmark"]'::jsonb,
    1,
    9.0,  -- accuracy_completeness_score
    8.5,  -- accuracy_cell_contents_score
    8.0,  -- accuracy_cell_placement_score
    'Task completed well, minor formula differences',
    7.5,  -- format_column_widths_score
    8.0,  -- format_alignment_score
    9.0,  -- format_decimal_places_score
    6.0,  -- format_colors_score
    8.5,  -- format_negative_numbers_score
    9.0,  -- format_thousands_separator_score
    'Formatting mostly correct, colors could be better',
    '2025-01-20 11:00:00',
    '2025-01-20 11:00:00'
);
```

**Usage Notes:**
- UNIQUE constraint allows one grading per (benchmark, task, run, tester)
- Multiple testers can grade the same task for inter-rater reliability
- All score fields are optional to allow partial grading
- `updated_at` changes on re-grading (UPSERT behavior)

---

## Indexes

### Current Indexes

```sql
-- Primary keys (automatically indexed)
-- benchmark_runs(benchmark_id)
-- test_cases(test_id)
-- programmatic_scores(score_id)
-- benchmark_grading(item_id)

-- Foreign key indexes
CREATE INDEX idx_programmatic_scores_benchmark_id
ON programmatic_scores(benchmark_id);

CREATE INDEX idx_benchmark_grading_benchmark_id
ON benchmark_grading(benchmark_id);

-- Time-series indexes
CREATE INDEX idx_benchmark_runs_created_at
ON benchmark_runs(created_at DESC);

CREATE INDEX idx_programmatic_scores_created_at
ON programmatic_scores(created_at DESC);

-- Search indexes
CREATE INDEX idx_test_cases_tags
ON test_cases USING GIN(tags);

CREATE INDEX idx_benchmark_grading_tester
ON benchmark_grading(tester_name);

-- Composite indexes for common queries
CREATE INDEX idx_programmatic_scores_lookup
ON programmatic_scores(benchmark_id, task_id, run_number);

CREATE INDEX idx_benchmark_grading_lookup
ON benchmark_grading(benchmark_id, task_id, run_number);
```

### Index Usage Guidelines

**When to add an index:**
- Column frequently used in WHERE clauses
- Column used in JOIN conditions
- Column used in ORDER BY
- Query execution time > 100ms consistently

**When NOT to add an index:**
- Table has < 1000 rows
- Column rarely queried
- Column has high cardinality (many unique values)
- Write performance is critical

---

## Common Queries

### Get Recent Benchmarks

```sql
-- Get benchmarks from last 24 hours
SELECT *
FROM benchmark_runs
WHERE created_at > NOW() - INTERVAL '24 hours'
ORDER BY created_at DESC;
```

### Get Benchmark Progress

```sql
-- Calculate completion percentage
SELECT
    benchmark_id,
    total_tasks,
    stage1_complete,
    stage1_failed,
    stage2_complete,
    ROUND(100.0 * stage1_complete / NULLIF(total_tasks, 0), 2) as stage1_percent,
    ROUND(100.0 * stage2_complete / NULLIF(total_tasks, 0), 2) as stage2_percent,
    CASE
        WHEN stage1_complete + stage1_failed = total_tasks THEN 'completed'
        WHEN stage1_failed > 0 THEN 'partial'
        ELSE 'running'
    END as derived_status
FROM benchmark_runs
WHERE benchmark_id = 'benchmark_2025_01_20_001';
```

### Get All Scores for Benchmark

```sql
-- Join programmatic and manual scores
SELECT
    ps.task_id,
    ps.run_number,
    ps.score as programmatic_score,
    ps.verification_type,
    bg.accuracy_completeness_score as manual_completeness,
    bg.accuracy_cell_contents_score as manual_cell_contents,
    bg.tester_name
FROM programmatic_scores ps
LEFT JOIN benchmark_grading bg
    ON ps.benchmark_id = bg.benchmark_id
    AND ps.task_id = bg.task_id
    AND ps.run_number = bg.run_number
WHERE ps.benchmark_id = 'benchmark_2025_01_20_001'
ORDER BY ps.task_id, ps.run_number;
```

### Get Average Scores by Tag

```sql
-- Analyze performance by test category
SELECT
    tag,
    COUNT(*) as test_count,
    ROUND(AVG(ps.score), 2) as avg_programmatic_score,
    ROUND(AVG(bg.accuracy_completeness_score), 2) as avg_manual_score
FROM test_cases tc
CROSS JOIN LATERAL jsonb_array_elements_text(tc.tags) as tag
LEFT JOIN programmatic_scores ps ON ps.task_id LIKE tc.test_id || '%'
LEFT JOIN benchmark_grading bg ON bg.task_id = tc.test_id
GROUP BY tag
ORDER BY test_count DESC;
```

### Find Tests Without Golden Files

```sql
-- Identify tests that can't be verified automatically
SELECT
    test_id,
    task_description,
    tags
FROM test_cases
WHERE golden_file IS NULL
ORDER BY created_at DESC;
```

### Get Grading Progress

```sql
-- See which tests have been manually graded
SELECT
    benchmark_id,
    COUNT(DISTINCT task_id) as graded_tasks,
    COUNT(DISTINCT tester_name) as unique_graders,
    ROUND(AVG(accuracy_completeness_score), 2) as avg_completeness,
    ROUND(AVG(format_column_widths_score), 2) as avg_format
FROM benchmark_grading
WHERE benchmark_id = 'benchmark_2025_01_20_001'
GROUP BY benchmark_id;
```

---

## Migrations

### Migration Strategy

1. **Additive Only** - Add new columns/tables, don't modify existing
2. **Default Values** - Always provide defaults for new columns
3. **Backward Compatible** - Old code must work with new schema
4. **Test First** - Apply to staging before production

### Example Migration

```sql
-- Migration: Add execution environment tracking
-- Date: 2025-01-20
-- Author: Infrastructure Team

BEGIN;

-- Add column with default
ALTER TABLE benchmark_runs
ADD COLUMN environment TEXT DEFAULT 'prod';

-- Backfill existing rows
UPDATE benchmark_runs
SET environment = 'prod'
WHERE environment IS NULL;

-- Make NOT NULL after backfill
ALTER TABLE benchmark_runs
ALTER COLUMN environment SET NOT NULL;

-- Add index for common query
CREATE INDEX idx_benchmark_runs_environment
ON benchmark_runs(environment);

COMMIT;
```

### Rolling Back Migrations

```sql
-- Rollback: Remove environment column
BEGIN;

DROP INDEX IF EXISTS idx_benchmark_runs_environment;
ALTER TABLE benchmark_runs DROP COLUMN IF EXISTS environment;

COMMIT;
```

---

## Data Retention

### Retention Policy

| Table | Retention | Archive Strategy |
|-------|-----------|------------------|
| `benchmark_runs` | 90 days | Archive to Ocean after 90 days |
| `test_cases` | Indefinite | Keep all test definitions |
| `programmatic_scores` | 90 days | Archive to Ocean after 90 days |
| `benchmark_grading` | 1 year | Archive to Ocean after 1 year |

### Archive Query

```sql
-- Archive old benchmark runs to Ocean
-- Run monthly
SELECT *
FROM benchmark_runs
WHERE created_at < NOW() - INTERVAL '90 days'
ORDER BY created_at;

-- After archiving, delete
DELETE FROM benchmark_runs
WHERE created_at < NOW() - INTERVAL '90 days';
```

### Vacuum and Maintenance

```sql
-- Run weekly to reclaim space
VACUUM ANALYZE benchmark_runs;
VACUUM ANALYZE programmatic_scores;
VACUUM ANALYZE benchmark_grading;

-- Reindex monthly
REINDEX TABLE benchmark_runs;
REINDEX TABLE programmatic_scores;
```

---

## Related Documents

- [01-architecture-overview.md](./01-architecture-overview.md) - System architecture
- [03-api-reference.md](./03-api-reference.md) - API documentation
- [04-development-guide.md](./04-development-guide.md) - Development best practices

---

**Questions?** Contact the infrastructure team or file an issue.
