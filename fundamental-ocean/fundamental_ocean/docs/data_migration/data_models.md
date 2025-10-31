### benchmark_programmatic_scores

Source table for programmatic verification scores (not part of core schema).

**Purpose**: Historical programmatic scores to be migrated into `verification_results`

**Primary Key**: `id` (SERIAL)

**Key Fields**:
```sql
id                  SERIAL PRIMARY KEY
run_id              TEXT
trial_number        INTEGER
original_task_id    TEXT
score               FLOAT
output_file         TEXT
created_at          TIMESTAMP
```

**Migration Target**: `verification_results` table with `type='programmatic'`

**Related**: [Programmatic Verification - Source Data](./programmatic_verification.md#source-data)

## Relationships

### Entity Relationship Diagram

```
traces (1) ──< verification_results (many)
   │
   │ (1:1)
   │
   └──> agent_traces (1)

verification_results (many) >── (0..1) agent_traces
                                       (verifier traces)
```

### Relationship Details

**traces → agent_traces** (1:1, required):
```sql
traces.agent_trace_id → agent_traces.id
```
Every trace has exactly one agent trace.

**traces → verification_results** (1:many, optional):
```sql
traces.verification_ids[] → verification_results.verification_id
```
Benchmark traces have 0+ verifications. User traces have 0.

**verification_results → agent_traces** (many:1, optional):
```sql
verification_results.verifier_trace_id → agent_traces.id
```
Agent verifications link to verifier trace. Programmatic verifications do not.

**verification_results → traces** (many:1, required):
```sql
verification_results.trace_id → traces.id
```
Every verification belongs to exactly one trace.

## Data Flow

### Shortcut Data Flow

```
GCS task/{request-id}/
├── task_{uuid}.json                    → agent_traces.trace_id
│                                       → traces.benchmark_run_id, task_id
├── task_{uuid}_result.json            → agent_traces.message_history
│                                       → traces.duration_ms, metadata
└── verifications/
    └── verification_0/
        └── result.json                 → verification_results (type='agent')
                                        → agent_traces (verifier)
```

### Longcut Data Flow

```
LangSmith API
└── Thread runs                         → agent_traces.langgraph_trace
                                        → executions (type='user')
                                            ↓
                                        [Linking phase]
                                            ↓
GCS benchmark_runs/{run}/
├── metadata.json                       → Update executions to type='benchmark'
└── verification_*/result.json         → verification_results (type='agent')
                                        → agent_traces (verifier)
                                            ↓
                                        [Programmatic phase]
                                            ↓
PostgreSQL benchmark_programmatic_scores
                                        → verification_results (type='programmatic')
```

**Related**: [Migration Workflow - Data Flow](./migration_workflow.md#data-flow)

## Common Queries

### Find Benchmark Traces with Scores

```sql
SELECT
  t.id,
  t.benchmark_run_id,
  t.task_id,
  vr.verification_id,
  vr.score,
  vr.type
FROM executions t
JOIN verification_results vr ON t.id = vr.trace_id
WHERE t.trace_type = 'benchmark'
ORDER BY t.benchmark_run_id, t.task_id, vr.verification_id;
```

### Find Agent Conversation History

```sql
SELECT
  t.id AS trace_id,
  t.task_id,
  at.agent_name,
  at.message_history,
  at.model
FROM executions t
JOIN agent_traces at ON t.agent_trace_id = at.id
WHERE t.benchmark_run_id = 'run_20241015_123456';
```

### Compare Agent vs Programmatic Scores

```sql
SELECT
  t.task_id,
  AVG(CASE WHEN vr.type = 'agent' THEN vr.score END) AS avg_agent_score,
  AVG(CASE WHEN vr.type = 'programmatic' THEN vr.score END) AS avg_prog_score
FROM executions t
JOIN verification_results vr ON t.id = vr.trace_id
WHERE t.benchmark_run_id = 'run_20241015_123456'
GROUP BY t.task_id;
```

### Find Verifications with Low Scores

```sql
SELECT
  t.benchmark_run_id,
  t.task_id,
  vr.verification_id,
  vr.score,
  vr.reason,
  at.message_history
FROM executions t
JOIN verification_results vr ON t.id = vr.trace_id
JOIN agent_traces at ON t.agent_trace_id = at.id
WHERE vr.score < 5.0
ORDER BY vr.score;
```

## Field Conventions

### Timestamps

All timestamps use `TIMESTAMP WITH TIME ZONE`:
- `created_at`: Record creation time
- `updated_at`: Last modification time
- `started_at`: Execution start time
- `ended_at`: Execution end time

Format: ISO 8601 with timezone (e.g., `2024-10-15T10:30:00+00:00`)

### File Paths

All GCS file paths stored as full `gs://` URIs:
```
gs://shortcut_bg_task/task/req_123/output.xlsx
gs://benchmark_runs/benchmark_20241015/task_01/output.xlsx
```

**Related**: [Common Patterns - File Paths](./common_patterns.md#file-paths)

### Arrays

Empty arrays vs NULL:
- `initial_files`: Empty array `[]` if no files (required for user traces)
- `output_files`: Empty array `[]` if no outputs
- `verification_ids`: Empty array `[]` if no verifications

### JSONB Fields

All JSONB fields store structured metadata:
- Use nested objects for organization
- Prefer flat structure when possible
- Store timestamps as ISO 8601 strings
- Store numbers as numbers (not strings)

## Migration Sources

### Shortcut Sources

| Field | Source | Location |
|-------|--------|----------|
| `benchmark_run_id` | `request_id` | `task_{uuid}.json` |
| `task_id` | `original_task_id` | `task_{uuid}.json` |
| `message_history` | `conversation_parts` | `task_{uuid}_result.json` |
| `duration_ms` | `total_time_ms` | `task_{uuid}_result.json` |
| `share_link` | `share_link` | `task_{uuid}_result.json` |
| `video_file` | `video_file` | `task_{uuid}_result.json` |

**Related**: [Shortcut Migration - Source Mapping](./shortcut_migration.md#source-mapping)

### Longcut Sources

| Field | Source | Location |
|-------|--------|----------|
| `langsmith_trace_id` | Trace ID | LangSmith API |
| `message_history` | `outputs.messages` | LangSmith run (node='agent') |
| `langgraph_trace` | Thread runs | LangSmith API |
| `started_at` | Earliest `start_time` | LangSmith runs |
| `ended_at` | Latest `end_time` | LangSmith runs |

**Related**: [Longcut Migration - Source Mapping](./longcut_migration.md#source-mapping)

## Next Steps

- **Shortcut Migration**: Read [shortcut_migration.md](./shortcut_migration.md)
- **Longcut Migration**: Read [longcut_migration.md](./longcut_migration.md)
- **Programmatic Verification**: Read [programmatic_verification.md](./programmatic_verification.md)
- **Complete Schema**: Read [Database Schema](../migration/database-schema.md)
