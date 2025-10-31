# Migration Documentation

This folder contains all the migration code for transferring data from various sources (GCS, LangSmith) to CloudSQL.

## Data Model Overview

All migrated data follows this structure in CloudSQL:

```sql
-- Core execution traces
executions (
    id: UUID
    trace_type: 'user' | 'benchmark'
    source: 'user' | 'benchmark' | 'langsmith'
    agent_trace_id: UUID -> agent_traces.id
    code_execution_environment: 'excel' | 'spreadjs'
    -- benchmark specific fields
    benchmark_run_id: TEXT
    task_id: TEXT
    verification_ids: TEXT[]
)

-- Agent conversation history
agent_traces (
    id: UUID
    agent_name: 'shortcut' | 'longcut' | 'verifier'
    trace_id: TEXT (external ID)
    message_history: JSONB
    langgraph_trace: JSONB (for LangSmith traces)
    model: TEXT
    tools: JSONB
)

-- Verification results
verification_results (
    verification_id: TEXT
    trace_id: UUID -> executions.id
    verifier_trace_id: UUID -> agent_traces.id (optional for programmatic)
    type: 'agent' | 'programmatic'
    score: FLOAT
    reason: TEXT (optional for programmatic)
    output_files: TEXT[]
    metadata: JSONB (contains trial info for programmatic)
)

-- Programmatic scores (source table)
benchmark_programmatic_scores (
    id: SERIAL
    run_id: TEXT (benchmark_run_id)
    trial_number: INTEGER (optional)
    original_task_id: TEXT
    score: FLOAT
    output_file: TEXT (optional)
    created_at: TIMESTAMP
)
```

## Shortcut Migrations

### Source: GCS `shortcut_bg_task` bucket

**Script**: `stream_gcs_to_cloudsql.py`

#### GCS Folder Structure:
```
task/{request-id}/
├── metadata.json                    # Request-level metadata
├── task_{task-uuid}.json           # Task definition
├── task_{task-uuid}_result.json    # Task execution result
└── task_{task-uuid}/
    └── verifications/
        ├── summary.json            # Verification summary
        └── verification_0/
            ├── result.json         # Verification result
            └── outputs/            # Output files
```

#### Field Mappings:

**executions table**:
- `trace_type`: 'benchmark'
- `source`: 'benchmark'
- `benchmark_run_id`: `task_def["request_id"]` (from task_{uuid}.json)
- `task_id`: `task_def["original_task_id"]` (from task_{uuid}.json)
- `code_execution_environment`: 'spreadjs'
- `duration_ms`: `task_result["total_time_ms"]` (from task_{uuid}_result.json)
- `metadata`: 
  - `share_link`: `task_result["share_link"]`
  - `video_file`: `gs://{bucket}/{task_result["video_file"]}`
  - `network_trace`: `task_result["network_trace"]`
- `execution_context`:
  - `shortcut_deployment_url`: `metadata["target_url"]` (from metadata.json)
  - `pr_link`: `metadata["pr_link"]`
  - `agent_commit_id`: `metadata["agent_commit_id"]`
- `output_files`: [`gs://{bucket}/{task_result["output_file"]}`]

**agent_traces table**:
- `agent_name`: 'shortcut'
- `trace_id`: `task_def["request_id"]`
- `message_history`: `task_result["conversation_parts"]` (from task_{uuid}_result.json)
- `model`: `task_def["model"]` (from task_{uuid}.json)
- `tools`: `task_def["tools"]` (from task_{uuid}.json)

**verification_results table**:
- `verification_id`: `{request_id}_{task_id}_{verification_index}`
- `score`: From `summary.json["results"][i]["score"]` or `result.json["score"]`
- `reason`: From `summary.json["results"][i]["reason"]` or `result.json["reason"]`
- `type`: 'agent'
- `output_files`: [`gs://{bucket}/task/{request}/task_{task}/verifications/verification_{n}/outputs/*`]
- `duration_ms`: `result_data["total_time_ms"]` (from verification result.json)

**verifier agent_traces**:
- `agent_name`: 'verifier'
- `trace_id`: `{request_id}_verification_{n}`
- `message_history`: `result_data["conversation_parts"]` (from verification result.json)
- `model`: 'claude-sonnet-4-20250514'

## Longcut Migrations

### 1. LangSmith User Traces

**Script**: `langsmith_to_cloudsql.py` + `langsmith_utils/`

**Source**: LangSmith API

#### Field Mappings:

**executions table**:
- `trace_type`: 'user'
- `source`: 'user'
- `code_execution_environment`: 'excel'
- `initial_files`: [] (required for user traces)
- `started_at`: Earliest `run["start_time"]` from thread_runs
- `ended_at`: Latest `run["end_time"]` from thread_runs
- `duration_ms`: Calculated from start/end times
- `metadata`:
  - `langsmith_trace_id`: LangSmith trace ID
  - `total_runs`: Count of runs in thread
  - `node_types`: Unique node names from runs
  - `run_ids`: All run IDs from thread
  - `session_id`: From first run with session_id

**agent_traces table**:
- `agent_name`: 'longcut'
- `trace_id`: LangSmith trace ID
- `message_history`: `run["outputs"]["messages"]` where node_name='agent'
- `model`: From `run["inputs"]["model"]` or 'claude-sonnet-4-5-20250929' (default)
- `langgraph_trace`: Full sanitized thread_runs with metadata:
  ```json
  {
    "trace_id": "langsmith_trace_id",
    "runs": [...sanitized thread_runs...],
    "source": "langsmith",
    "extracted_at": "ISO timestamp"
  }
  ```

### 2. Linking Benchmark Runs to LangSmith Traces

**Script**: `link_gcs_benchmarks_to_langsmith.py`

**Source**: GCS `benchmark_runs/` folder + PostgreSQL

#### GCS Folder Structure:
```
benchmark_runs/{benchmark_id}/
├── metadata.json                    # Benchmark metadata (not used for linking)
└── {task_name}/
    └── {run_id}_run_{timestamp}_{index}/
        ├── metadata.json           # Contains run_id for matching
        ├── output.xlsx            # Task output
        ├── run.json               # Run details
        └── {verification_id}_vf_{timestamp}_{index}/
            ├── metadata.json
            ├── result.json
            └── video/
```

#### Linking Process:

1. **Find Matching Trace**:
   - Read `run_id` from `benchmark_runs/{id}/{task}/{run}/metadata.json`
   - Query PostgreSQL: `agent_trace.langgraph_trace->metadata->client_id = run_id`

2. **Update Existing Trace**:
   - Change `source`: 'user' → 'benchmark'
   - Change `trace_type`: 'user' → 'benchmark'
   - Add `task_id`: From folder structure or metadata
   - Add `benchmark_run_id`: From benchmark folder name
   - Add `verification_ids`: List of verification IDs

3. **Add Verification Results**:
   - Same structure as Shortcut verifications
   - `verification_id`: `{run_id}_{task_id}_{verification_index}`
   - Verifier traces created with agent_name='verifier'

### 3. Programmatic Verification Migration

**Script**: `programmatic_verification_migration.py`

**Source**: PostgreSQL `benchmark_programmatic_scores` table

#### Migration Process:

1. **Find Matching Trace**:
   - Query traces where:
     - `trace_type = 'benchmark'`
     - `benchmark_run_id` = score's `run_id`
     - `task_id` = score's `original_task_id`

2. **Extract Trial Number**:
   - From score's `trial_number` field (if present)
   - From `output_file` path for SpreadJS: `_run_(\d+)/`
   - From trace's `client_id` for Excel: `_run_\d+_(\d+)$`
   - Default to 0 if not found

3. **Create Verification Result**:
   - `verification_id`: `programmatic-verification-{score_id}`
   - `type`: 'programmatic'
   - `score`: From programmatic score
   - `verifier_trace_id`: NULL (no verifier agent for programmatic)
   - `metadata`: Contains trial info, migration details, original fields

4. **Update Trace**: 
   - Add verification_id to trace's `verification_ids` array

## Migration Scripts Summary

| Script | Purpose | Source | Target |
|--------|---------|--------|--------|
| `stream_gcs_to_cloudsql.py` | Migrate Shortcut benchmark runs | GCS `task/` folder | CloudSQL (new traces) |
| `langsmith_to_cloudsql.py` | Extract LangSmith user traces | LangSmith API | JSON files + CloudSQL |
| `longcut_gcs_to_cloudsql.py` | Link benchmarks to existing traces | GCS `benchmark_runs/` + PostgreSQL | CloudSQL (update existing) |
| `programmatic_verification_migration.py` | Migrate programmatic scores | PostgreSQL `benchmark_programmatic_scores` | CloudSQL `verification_results` |
| `download_benchmark_run.py` | Download specific benchmark runs | GCS | Local filesystem |

## Data Flow and Dependencies

1. **Longcut (Excel) Flow**:
   ```
   LangSmith API → langsmith_trace_retrieval.py → traces (type='user')
                                                    ↓
   GCS benchmark_runs/ → longcut_gcs_to_cloudsql.py → traces (type='benchmark')
                                                        ↓
   benchmark_programmatic_scores → programmatic_verification_migration.py → verification_results
   ```

2. **Shortcut (SpreadJS) Flow**:
   ```
   GCS task/ → stream_gcs_to_cloudsql.py → traces + verification_results
   ```

3. **Migration Order Requirements**:
   - LangSmith traces must be imported before linking benchmarks
   - Benchmark traces must exist before migrating programmatic scores
   - Run in order: LangSmith → Longcut GCS → Programmatic Verification

## Common Patterns

1. **Verification IDs**: 
   - Agent: `{parent_id}_{task_id}_{index}`
   - Programmatic: `programmatic-verification-{score_id}`
2. **GCS Paths**: Always stored as `gs://{bucket_name}/{path}`
3. **Model Defaults**: 
   - Shortcut: From task definition
   - Longcut: 'claude-sonnet-4-5-20250929'
   - Verifier: 'claude-sonnet-4-20250514'
4. **Trace IDs**: External IDs (request_id, langsmith_trace_id) stored in `agent_traces.trace_id`
5. **Environment**: 
   - Shortcut: 'spreadjs'
   - Longcut: 'excel'