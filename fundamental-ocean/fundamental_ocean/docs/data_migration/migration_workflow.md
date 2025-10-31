# Migration Workflow

End-to-end process for migrating benchmark and trace data into CloudSQL.

## Overview

This document describes the complete migration workflow, execution order, and data flow for consolidating agent execution data from multiple sources.

**Related**: [README](./README.md) - Overview and quick start

## Execution Order

Migrations must be executed in this specific order to maintain referential integrity:

```
1. Longcut: LangSmith Import
   ↓
2. Shortcut: GCS Benchmarks
   ↓
3. Longcut: Link Benchmarks
   ↓
4. Programmatic: Verification Scores
```

### Why This Order?

**Dependency Chain**:
1. **LangSmith first**: Creates base user traces that benchmarks will link to
2. **Shortcut independent**: Can run anytime (no dependencies on Longcut)
3. **Benchmark linking**: Requires existing traces from LangSmith import
4. **Programmatic scores**: Requires existing benchmark traces to link verifications

**Parallel Execution**:
- Shortcut and Longcut (LangSmith) can run in parallel
- Linking and programmatic must run sequentially after their dependencies

## Complete Migration Process

### Phase 1: LangSmith User Traces (Longcut)

**Purpose**: Import real user interactions from LangSmith

**Script**: `langsmith_to_cloudsql.py`

**Steps**:
1. Export traces from LangSmith API
2. Extract conversation history and LangGraph traces
3. Insert into CloudSQL as `type='user'`

**Output**:
- `traces` records with `trace_type='user'`
- `agent_traces` records with `agent_name='longcut'`
- No verifications yet

**Duration**: ~5-10 minutes per 100 traces

**Related**: [Longcut Migration - LangSmith Import](./longcut_migration.md#langsmith-import)

### Phase 2: Shortcut Benchmarks (Shortcut)

**Purpose**: Import SpreadJS benchmark runs

**Script**: `shortcut_gcs_to_cloudsql.py`

**Steps**:
1. Read task definitions and results from GCS
2. Extract conversation history and metadata
3. Process verification results
4. Insert complete traces with verifications

**Output**:
- `traces` records with `trace_type='benchmark'`, `code_execution_environment='spreadjs'`
- `agent_traces` records with `agent_name='shortcut'`
- `verification_results` records with `type='agent'`
- Verifier `agent_traces` records

**Duration**: ~2-3 minutes per 50 tasks

**Related**: [Shortcut Migration](./shortcut_migration.md)

### Phase 3: Longcut Benchmark Linking

**Purpose**: Convert user traces to benchmark traces and add verifications

**Script**: `longcut_gcs_to_cloudsql.py`

**Steps**:
1. Query GCS benchmark runs
2. Find matching user traces by `client_id`
3. Update trace type from `user` to `benchmark`
4. Add verification results from GCS

**Output**:
- Updated `traces` with `trace_type='benchmark'`
- `verification_results` records with `type='agent'`
- Verifier `agent_traces` records

**Duration**: ~5-10 minutes per 50 benchmarks

**Related**: [Longcut Migration - Benchmark Linking](./longcut_migration.md#benchmark-linking)

### Phase 4: Programmatic Verification

**Purpose**: Add automated verification scores

**Script**: `programmatic_verification_migration.py`

**Steps**:
1. Query `benchmark_programmatic_scores` table
2. Find matching benchmark traces
3. Extract trial numbers from various sources
4. Insert programmatic verifications

**Output**:
- `verification_results` records with `type='programmatic'`
- Updated `traces.verification_ids` arrays

**Duration**: ~1-2 minutes per 100 scores

**Related**: [Programmatic Verification](./programmatic_verification.md)

## Data Flow Diagrams

### Shortcut Flow

```
GCS: shortcut_bg_task/
  └── task/{request-id}/
      ├── metadata.json
      │   └── target_url, pr_link, agent_commit_id
      │       ↓
      │   traces.execution_context
      │
      ├── task_{uuid}.json
      │   └── request_id, original_task_id, model, tools
      │       ↓
      │   traces.benchmark_run_id, task_id
      │   agent_traces.trace_id, model, tools
      │
      ├── task_{uuid}_result.json
      │   └── conversation_parts, total_time_ms, share_link, output_file
      │       ↓
      │   agent_traces.message_history
      │   traces.duration_ms, metadata, output_files
      │
      └── task_{uuid}/verifications/
          ├── summary.json
          │   └── results[].score, reason
          │       ↓
          │   verification_results.score, reason
          │
          └── verification_0/
              ├── result.json
              │   └── conversation_parts, total_time_ms
              │       ↓
              │   agent_traces.message_history (verifier)
              │   verification_results.duration_ms
              │
              └── outputs/
                  └── *.xlsx
                      ↓
                  verification_results.output_files
```

### Longcut Flow

```
Phase 1: LangSmith Import
─────────────────────────
LangSmith API
  └── Project threads
      └── Thread runs[]
          ├── run.start_time, run.end_time
          │   ↓
          │ traces.started_at, ended_at, duration_ms
          │
          ├── run.outputs.messages (where node='agent')
          │   ↓
          │ agent_traces.message_history
          │
          ├── run.inputs.model
          │   ↓
          │ agent_traces.model
          │
          └── thread_runs (sanitized)
              ↓
            agent_traces.langgraph_trace

Phase 2: Benchmark Linking
───────────────────────────
GCS: benchmark_runs/{benchmark_id}/
  └── {task_name}/{run_id}_run_*/
      ├── metadata.json
      │   └── run_id
      │       ↓
      │   Query: agent_traces.langgraph_trace->>'metadata'->>'client_id' = run_id
      │       ↓
      │   Find matching trace
      │
      ├── output.xlsx
      │   ↓
      │ traces.output_files
      │
      └── {verification_id}_vf_*/
          └── result.json
              └── conversation_parts, score, reason
                  ↓
              verification_results
              agent_traces (verifier)

Phase 3: Programmatic Scores
─────────────────────────────
PostgreSQL: benchmark_programmatic_scores
  └── score record
      ├── run_id, original_task_id
      │   ↓
      │ Query: traces WHERE benchmark_run_id = run_id AND task_id = original_task_id
      │
      ├── trial_number (or extract from output_file/client_id)
      │   ↓
      │ Match specific trace by trial
      │
      └── score
          ↓
        verification_results (type='programmatic')
```

## Migration Scripts

### Primary Scripts

| Script | Phase | Purpose | Input | Output |
|--------|-------|---------|-------|--------|
| `langsmith_to_cloudsql.py` | 1 | Import LangSmith traces | LangSmith API | User traces |
| `shortcut_gcs_to_cloudsql.py` | 2 | Import Shortcut benchmarks | GCS `shortcut_bg_task` | Benchmark traces |
| `longcut_gcs_to_cloudsql.py` | 3 | Link benchmarks to traces | GCS `benchmark_runs` | Updated traces + verifications |
| `programmatic_verification_migration.py` | 4 | Add programmatic scores | PostgreSQL | Programmatic verifications |

### Supporting Scripts

| Script | Purpose |
|--------|---------|
| `retrieve_benchmark_run.py` | Download specific benchmark from GCS |
| `utils/alembic_utils.py` | Database connection and helpers |
| `langsmith_export/` | LangSmith API utilities |
| `longcut_utils/` | Longcut-specific helpers |
| `programmatic_migration_utils/` | Programmatic verification helpers |

**Related**: [Scripts Reference](./scripts_reference.md)

## Verification Steps

### After Each Phase

**Check record counts**:
```bash
psql $DATABASE_URL -c "
  SELECT
    trace_type,
    source,
    code_execution_environment,
    COUNT(*) as count
  FROM executions
  GROUP BY trace_type, source, code_execution_environment;
"
```

**Check verification linkage**:
```bash
psql $DATABASE_URL -c "
  SELECT
    t.trace_type,
    vr.type AS verification_type,
    COUNT(*) as count
  FROM executions t
  LEFT JOIN verification_results vr ON t.id = vr.trace_id
  GROUP BY t.trace_type, vr.type;
"
```

**Check for orphaned records**:
```bash
# Agent traces without traces
psql $DATABASE_URL -c "
  SELECT COUNT(*)
  FROM agent_traces at
  WHERE NOT EXISTS (
    SELECT 1 FROM executions t WHERE t.agent_trace_id = at.id
  );
"

# Verifications without traces
psql $DATABASE_URL -c "
  SELECT COUNT(*)
  FROM verification_results vr
  WHERE NOT EXISTS (
    SELECT 1 FROM executions t WHERE t.id = vr.trace_id
  );
"
```

### Complete Migration Verification

**Summary query**:
```sql
SELECT
  'Total Traces' AS metric,
  COUNT(*) AS value
FROM executions

UNION ALL

SELECT
  'Benchmark Traces',
  COUNT(*)
FROM executions
WHERE trace_type = 'benchmark'

UNION ALL

SELECT
  'User Traces',
  COUNT(*)
FROM executions
WHERE trace_type = 'user'

UNION ALL

SELECT
  'Agent Verifications',
  COUNT(*)
FROM verification_results
WHERE type = 'agent'

UNION ALL

SELECT
  'Programmatic Verifications',
  COUNT(*)
FROM verification_results
WHERE type = 'programmatic'

UNION ALL

SELECT
  'Shortcut Traces',
  COUNT(*)
FROM executions
WHERE code_execution_environment = 'spreadjs'

UNION ALL

SELECT
  'Longcut Traces',
  COUNT(*)
FROM executions
WHERE code_execution_environment = 'excel';
```

## Rollback Strategy

### Rollback Individual Phase

Each phase can be rolled back independently:

**Phase 1 (LangSmith)**:
```sql
-- Remove imported user traces
DELETE FROM verification_results
WHERE trace_id IN (
  SELECT id FROM executions WHERE source = 'user' AND trace_type = 'user'
);

DELETE FROM executions
WHERE source = 'user' AND trace_type = 'user';

-- Orphaned agent traces cleaned up by application logic
```

**Phase 2 (Shortcut)**:
```sql
-- Remove Shortcut benchmarks
DELETE FROM verification_results
WHERE trace_id IN (
  SELECT id FROM executions WHERE code_execution_environment = 'spreadjs'
);

DELETE FROM executions
WHERE code_execution_environment = 'spreadjs';
```

**Phase 3 (Linking)**:
```sql
-- Revert benchmarks back to user traces
UPDATE executions
SET
  trace_type = 'user',
  source = 'user',
  benchmark_run_id = NULL,
  task_id = NULL,
  verification_ids = ARRAY[]::TEXT[]
WHERE code_execution_environment = 'excel'
  AND trace_type = 'benchmark';

-- Remove verifications
DELETE FROM verification_results
WHERE trace_id IN (
  SELECT id FROM executions WHERE code_execution_environment = 'excel'
);
```

**Phase 4 (Programmatic)**:
```sql
-- Remove programmatic verifications
DELETE FROM verification_results
WHERE type = 'programmatic';

-- Clean up verification_ids arrays
UPDATE executions
SET verification_ids = ARRAY(
  SELECT unnest(verification_ids)
  EXCEPT
  SELECT verification_id
  FROM verification_results
  WHERE type = 'programmatic'
)
WHERE trace_type = 'benchmark';
```

### Complete Rollback

**WARNING**: This removes ALL migrated data!

```sql
-- Remove all verifications
TRUNCATE verification_results;

-- Remove all traces
TRUNCATE traces;

-- Remove all agent traces
TRUNCATE agent_traces;

-- Reset sequences if needed
ALTER SEQUENCE benchmark_programmatic_scores_id_seq RESTART;
```

### Idempotency

All migrations should be idempotent (safe to re-run):

```python
# Check before insert
existing = check_existing(trace_id)
if existing:
    # Update if needed
    update_trace(trace_id, data)
else:
    # Insert new
    insert_trace(data)
```

### Logging

Log progress and errors:
```python
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

logger.info(f"Processing batch {batch_num}/{total_batches}")
logger.error(f"Failed to migrate trace {trace_id}: {error}")
```

### Dry Run

Support dry-run mode:
```python
# In migration script
if args.dry_run:
    logger.info(f"[DRY RUN] Would insert trace: {trace_id}")
    # Don't commit
else:
    insert_trace(data)
    conn.commit()
```

### Progress Tracking

Track migration progress:
```python
from tqdm import tqdm

for record in tqdm(records, desc="Migrating traces"):
    migrate_record(record)
```

### Validation

Validate data before migration:
```python
def validate_trace(data):
    assert data['trace_type'] in ['user', 'benchmark']
    assert data['code_execution_environment'] in ['excel', 'spreadjs']
    assert data['agent_trace_id'] is not None
    # ... more validations

try:
    validate_trace(trace_data)
    insert_trace(trace_data)
except AssertionError as e:
    logger.error(f"Validation failed: {e}")
```

## Next Steps

- **Shortcut Migration**: Read [shortcut_migration.md](./shortcut_migration.md)
- **Longcut Migration**: Read [longcut_migration.md](./longcut_migration.md)
- **Programmatic Verification**: Read [programmatic_verification.md](./programmatic_verification.md)
- **Scripts Reference**: Read [scripts_reference.md](./scripts_reference.md)
