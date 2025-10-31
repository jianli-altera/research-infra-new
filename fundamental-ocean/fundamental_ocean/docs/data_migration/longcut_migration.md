### Output

After LangSmith import:
- `traces` with `trace_type='user'`, `source='user'/'langsmith'`, `code_execution_environment='excel'`
- `agent_traces` with `agent_name='longcut'`, `langgraph_trace` containing full execution data

## Phase 2: Benchmark Linking

### Overview

Link GCS benchmark runs to existing LangSmith traces and convert them to benchmark traces.

**Purpose**: Connect benchmarks to user traces, add verifications

**Duration**: ~5-10 minutes per 50 benchmarks

### Data Source

GCS bucket structure:

```
gs://benchmark_runs/{benchmark_id}/
├── metadata.json                    # Benchmark metadata
└── {task_name}/
    └── {run_id}_run_{timestamp}_{index}/
        ├── metadata.json           # Contains run_id for matching
        ├── output.xlsx
        ├── run.json
        └── {verification_id}_vf_{timestamp}_{index}/
            ├── metadata.json
            ├── result.json
            └── video/
```

**Key File**: `{run}/metadata.json` contains `run_id` used to match with LangSmith trace's `client_id`.

### Linking Process

1. **Find matching trace** by querying where `langgraph_trace->'metadata'->>'client_id'` matches `run_id`
2. **Update trace** to `type='benchmark'`, add `benchmark_run_id`, `task_id`, `output_files`
3. **Add verifications** from `result.json` files
4. **Create verifier agent traces** with `agent_name='verifier'`

**Implementation**: See [longcut_gcs_to_cloudsql.py](../../migration/longcut_gcs_to_cloudsql.py)

### Field Mappings

#### executions Table (Updates)

| CloudSQL Field | GCS Source | Notes |
|----------------|------------|-------|
| `trace_type` | Constant | Updated to `'benchmark'` |
| `source` | Constant | Updated to `'benchmark'` |
| `benchmark_run_id` | Benchmark folder name | e.g., `benchmark_20241015` |
| `task_id` | Task folder name | e.g., `task_excel_01` |
| `output_files` | `output.xlsx` path | As `gs://` URI |
| `verification_ids` | Generated | `["{run_id}_{task_id}_0", ...]` |

#### verification_results Table

| CloudSQL Field | GCS Source | Notes |
|----------------|------------|-------|
| `verification_id` | Generated | `{run_id}_{task_id}_{index}` |
| `type` | Constant | Always `'agent'` |
| `score` | `score` from `result.json` | 0.0 to 10.0 |
| `reason` | `reason` from `result.json` | Explanation |
| `duration_ms` | `total_time_ms` | Verification duration |
| `verifier_trace_id` | Generated | Links to verifier agent trace |

### Running Benchmark Linking

```bash
cd fundamental-ocean/fundamental_ocean/migration

# Link all benchmarks in a folder
python longcut_gcs_to_cloudsql.py \
  --benchmark-id benchmark_20241015 \
  --bucket benchmark_runs

# Link specific task
python longcut_gcs_to_cloudsql.py \
  --benchmark-id benchmark_20241015 \
  --task-name task_excel_01

# Dry run
python longcut_gcs_to_cloudsql.py \
  --benchmark-id benchmark_20241015 \
  --dry-run
```

### Verification ID Format

Longcut verification IDs: `{run_id}_{task_id}_{index}`

### Check Phase 2 Linking

```sql
SELECT COUNT(*) AS longcut_benchmark_traces
FROM executions
WHERE code_execution_environment = 'excel' AND trace_type = 'benchmark';
```

### Verify LangGraph Traces

```sql
SELECT
  t.id, t.task_id,
  at.langgraph_trace->'metadata'->>'client_id' AS client_id,
  jsonb_array_length(at.langgraph_trace->'runs') AS run_count
FROM executions t
JOIN agent_traces at ON t.agent_trace_id = at.id
WHERE t.code_execution_environment = 'excel'
LIMIT 10;
```

### Check Verification Coverage

```sql
SELECT
  t.benchmark_run_id,
  COUNT(DISTINCT t.task_id) AS total_tasks,
  COUNT(DISTINCT vr.verification_id) AS total_verifications,
  AVG(vr.score) AS avg_score
FROM executions t
LEFT JOIN verification_results vr ON t.id = vr.trace_id
WHERE t.code_execution_environment = 'excel' AND t.trace_type = 'benchmark'
GROUP BY t.benchmark_run_id;
```

## Next Steps

- **Programmatic Verification**: Read [programmatic_verification.md](./programmatic_verification.md)
- **Migration Workflow**: Read [migration_workflow.md](./migration_workflow.md)
- **Data Models**: Read [data_models.md](./data_models.md)
